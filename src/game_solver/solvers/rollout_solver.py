"""フロンティア枝刈りと高速距離誘導モンテカルロ・ロールアウトによる探索ソルバー。"""

from __future__ import annotations

from collections import deque
from math import log, sqrt
from random import Random
from time import perf_counter
from typing import Final

from game_solver.game import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    Action,
    BatteryFacility,
    EmergencyFacility,
    Facility,
    PowerPlant,
    Problem,
    Rotate,
    Solver,
    Wait,
    Wire,
)
from game_solver.game.wire import WireMask, wire_orientations

_DIRECTIONS: Final = (
    (0, -1, UP, DOWN),
    (1, 0, RIGHT, LEFT),
    (0, 1, DOWN, UP),
    (-1, 0, LEFT, RIGHT),
)


# セル番号で参照する配列に格納する施設種別
_NO_FACILITY: Final = 0
_NORMAL_FACILITY: Final = 1
_BATTERY_FACILITY: Final = 2
_EMERGENCY_FACILITY: Final = 3
_NO_FACILITY_SLOT: Final = -1
_UNREACHABLE_DISTANCE: Final = 999


# ロールアウト方策の評価係数
_TARGET_LIMIT: Final = 4
_BATTERY_LOOKAHEAD: Final = 5
_EMPTY_BATTERY_WEIGHT: Final = 1.8
_LOW_BATTERY_WEIGHT: Final = 1.2
_EMERGENCY_BONUS_WEIGHT: Final = 1.3
_EMERGENCY_URGENCY_WEIGHT: Final = 1.5
_TARGET_DISTANCE_WEIGHT: Final = 1.2
_TARGET_CONNECTION_WEIGHT: Final = 3.0
_OTHER_CONNECTION_WEIGHT: Final = 2.0
_PATH_PROGRESS_WEIGHT: Final = 1.4
_CUT_LOOKAHEAD: Final = 5
_BATTERY_CUT_LOOKAHEAD: Final = 4
_CUT_WEIGHT: Final = 0.7
_MIN_MOVE_GAIN: Final = 0.1
_BEST_MOVE_CHANCE: Final = 0.72
_WEIGHTED_MOVE_LIMIT: Final = 3

# ターン内の候補の絞り込みと UCB1 による試行配分
_EARLY_GAME_REMAINING_TURNS: Final = 18
_MIN_REMAINING_BUDGET_SEC: Final = 0.002
_UCB_EXPLORATION_WEIGHT: Final = 0.3
_UCB_MIN_SCORE_SCALE: Final = 120.0
_UCB_SCORE_OFFSET: Final = 300


class _FastBoard:
    """ロールアウトの高速シミュレーション用に盤面構造と施設距離を平坦化した表現。"""

    def __init__(self, problem: Problem) -> None:
        self.width = problem.width
        self.height = problem.height
        self.size = self.width * self.height
        self.turn_limit = problem.turn_limit

        self.is_plant = [False] * self.size
        self.is_wire = [False] * self.size
        self.initial_masks = [0] * self.size
        self.orientations: list[tuple[WireMask, ...]] = [() for _ in range(self.size)]
        self.rotatable_wires: list[int] = []

        self.fac_kind = [_NO_FACILITY] * self.size
        self.fac_points = [0] * self.size
        self.fac_slot = [_NO_FACILITY_SLOT] * self.size

        self.plants: list[int] = []
        self.normals: list[tuple[int, int]] = []
        self.batteries: list[tuple[int, int, int]] = []
        self.emergencies: list[tuple[int, int, int, int]] = []
        self.all_facilities: list[tuple[int, int, int, int]] = []
        self.neighbors: list[tuple[tuple[int, int, int], ...]] = [
            () for _ in range(self.size)
        ]

        battery_slot = {pos: idx for idx, pos in enumerate(problem.battery_positions)}
        emergency_slot = {
            pos: idx for idx, pos in enumerate(problem.emergency_positions)
        }

        for y, row in enumerate(problem.board):
            for x, cell in enumerate(row):
                idx = y * self.width + x

                match cell:
                    case PowerPlant():
                        self.is_plant[idx] = True
                        self.plants.append(idx)

                    case Wire(initial_mask=initial_mask):
                        self.is_wire[idx] = True
                        self.initial_masks[idx] = initial_mask
                        orients = wire_orientations(initial_mask)
                        self.orientations[idx] = orients
                        if len(orients) > 1:
                            self.rotatable_wires.append(idx)

                    case Facility(points=points):
                        self.fac_kind[idx] = _NORMAL_FACILITY
                        self.fac_points[idx] = points
                        self.normals.append((idx, points))
                        self.all_facilities.append(
                            (idx, _NORMAL_FACILITY, points, _NO_FACILITY_SLOT)
                        )

                    case BatteryFacility(points=points):
                        slot = battery_slot[(x, y)]
                        self.fac_kind[idx] = _BATTERY_FACILITY
                        self.fac_points[idx] = points
                        self.fac_slot[idx] = slot
                        self.all_facilities.append(
                            (idx, _BATTERY_FACILITY, points, slot)
                        )

                    case EmergencyFacility(points=points):
                        slot = emergency_slot[(x, y)]
                        self.fac_kind[idx] = _EMERGENCY_FACILITY
                        self.fac_points[idx] = points
                        self.fac_slot[idx] = slot
                        self.all_facilities.append(
                            (idx, _EMERGENCY_FACILITY, points, slot)
                        )

        for x, y in problem.battery_positions:
            bcell = problem.board[y][x]
            assert isinstance(bcell, BatteryFacility)
            self.batteries.append((y * self.width + x, bcell.points, bcell.capacity))

        for x, y in problem.emergency_positions:
            ecell = problem.board[y][x]
            assert isinstance(ecell, EmergencyFacility)
            self.emergencies.append(
                (y * self.width + x, ecell.points, ecell.deadline, ecell.bonus)
            )

        for y in range(self.height):
            for x in range(self.width):
                idx = y * self.width + x
                if problem.board[y][x] is None:
                    continue

                adj: list[tuple[int, int, int]] = []
                for dx, dy, outlet, inlet in _DIRECTIONS:
                    nx, ny = x + dx, y + dy
                    if (
                        0 <= nx < self.width
                        and 0 <= ny < self.height
                        and problem.board[ny][nx] is not None
                    ):
                        adj.append((ny * self.width + nx, outlet, inlet))
                self.neighbors[idx] = tuple(adj)

        self.fac_dists: list[list[int]] = [
            self._bfs_from_cell(f_idx) for f_idx, _, _, _ in self.all_facilities
        ]
        self._visited = [0] * self.size
        self._stamp = 0

    def _bfs_from_cell(self, target_idx: int) -> list[int]:
        """対象施設から配線網を逆向きに辿った最短ホップ数を求める。"""

        d = [_UNREACHABLE_DISTANCE] * self.size
        d[target_idx] = 0
        q: deque[int] = deque([target_idx])
        while q:
            u = q.popleft()
            nd = d[u] + 1
            for v, _, _ in self.neighbors[u]:
                if self.is_wire[v] and d[v] > nd:
                    d[v] = nd
                    q.append(v)
        return d

    def compute_powered(self, masks: list[int]) -> tuple[int, list[int]]:
        """全発電所から到達可能なマスを BFS し、(stamp, 未通電隣接を持つ境界セル) を返す。"""

        self._stamp += 1
        stamp = self._stamp
        visited = self._visited
        neighbors = self.neighbors

        stack = list(self.plants)
        for p in stack:
            visited[p] = stamp

        boundary: list[int] = []
        while stack:
            u = stack.pop()
            umask = masks[u]
            u_is_wire = umask != 0
            has_unpowered_adj = False
            for v, outlet, inlet in neighbors[u]:
                if visited[v] == stamp:
                    continue
                has_unpowered_adj = True
                if u_is_wire and not (umask & outlet):
                    continue
                vmask = masks[v]
                if vmask != 0:
                    if not (vmask & inlet):
                        continue
                    stack.append(v)
                elif not u_is_wire:
                    continue
                visited[v] = stamp
            if has_unpowered_adj:
                boundary.append(u)
        return stamp, boundary

    def step(
        self,
        masks: list[int],
        charge: list[int],
        ever: list[int],
        turn: int,
        score: int,
        move: tuple[int, int] | None,
    ) -> tuple[int, int, int, list[int]]:
        """1手適用して (新turn, 新score, stamp, boundary) を返す。"""

        if move is not None:
            masks[move[0]] = move[1]

        stamp, boundary = self.compute_powered(masks)
        visited = self._visited
        turn += 1
        pts = 0

        for idx, fpts in self.normals:
            if visited[idx] == stamp:
                pts += fpts

        for slot, (idx, bpts, cap) in enumerate(self.batteries):
            if visited[idx] == stamp:
                charge[slot] = cap
                pts += bpts
            elif charge[slot] > 0:
                charge[slot] -= 1
                pts += bpts

        for slot, (idx, epts, deadline, bonus) in enumerate(self.emergencies):
            if visited[idx] == stamp:
                pts += epts
                if not ever[slot] and turn <= deadline:
                    pts += bonus
                ever[slot] = 1

        return turn, score + pts, stamp, boundary

    def frontier_moves(
        self, masks: list[int], stamp: int, boundary: list[int]
    ) -> list[tuple[int, int] | None]:
        """通電境界とそれに隣接する未通電配線のみを候補手にする。"""

        orientations = self.orientations
        neighbors = self.neighbors
        visited = self._visited
        frontier_wires: set[int] = set()

        for u in boundary:
            if self.is_wire[u] and len(orientations[u]) > 1:
                frontier_wires.add(u)
            for v, _, _ in neighbors[u]:
                if visited[v] != stamp and self.is_wire[v] and len(orientations[v]) > 1:
                    frontier_wires.add(v)

        moves: list[tuple[int, int] | None] = []
        for idx in frontier_wires:
            cur = masks[idx]
            for m in orientations[idx]:
                if m != cur:
                    moves.append((idx, m))
        moves.append(None)
        return moves

    def rollout_policy_move(
        self,
        rng: Random,
        masks: list[int],
        charge: list[int],
        ever: list[int],
        turn: int,
        stamp: int,
        boundary: list[int],
    ) -> tuple[int, int] | None:
        """境界セルのみを走査する高速確率的方策で次の1手を選ぶ。"""

        visited = self._visited
        neighbors = self.neighbors
        orientations = self.orientations
        rem = self.turn_limit - turn
        fac_dists = self.fac_dists

        # 価値の高い未通電（または要充電）ターゲットを上位4件に絞る
        scored_targets: list[tuple[float, int, int]] = []
        for f_i, (f_idx, f_kind, f_pts, f_slot) in enumerate(self.all_facilities):
            if visited[f_idx] == stamp:
                continue
            if f_kind == _NORMAL_FACILITY:
                val = float(f_pts * rem)
            elif f_kind == _BATTERY_FACILITY:
                if charge[f_slot] > 1:
                    continue
                val = float(
                    f_pts
                    * min(rem, _BATTERY_LOOKAHEAD)
                    * (
                        _EMPTY_BATTERY_WEIGHT
                        if charge[f_slot] == 0
                        else _LOW_BATTERY_WEIGHT
                    )
                )
            else:
                _, _, deadline, bonus = self.emergencies[f_slot]
                val = float(f_pts * rem)
                if not ever[f_slot] and turn + 1 <= deadline:
                    val += float(bonus) * (
                        _EMERGENCY_BONUS_WEIGHT
                        + _EMERGENCY_URGENCY_WEIGHT / (1.0 + deadline - turn)
                    )

            d_table = fac_dists[f_i]
            best_d = _UNREACHABLE_DISTANCE
            for u in boundary:
                du = d_table[u]
                if du < best_d:
                    best_d = du
            if best_d <= rem + 1:
                scored_targets.append(
                    (val / (1.0 + _TARGET_DISTANCE_WEIGHT * best_d), f_i, f_idx)
                )

        if not scored_targets:
            return None

        scored_targets.sort(key=lambda t: t[0], reverse=True)
        top_targets = scored_targets[:_TARGET_LIMIT]

        # 境界から1手動かせる配線だけを集める
        candidate_wires: dict[int, int] = {}
        for u in boundary:
            if self.is_wire[u] and len(orientations[u]) > 1:
                # 既に通電中なので接続元（給電側）の向きを保つため全方向計算は後段で行う
                candidate_wires.setdefault(u, 0)
            for v, outlet, inlet in neighbors[u]:
                if (
                    visited[v] != stamp
                    and self.is_wire[v]
                    and len(orientations[v]) > 1
                    and (not self.is_wire[u] or (masks[u] & outlet))
                ):
                    candidate_wires[v] = candidate_wires.get(v, 0) | inlet

        best_moves: list[tuple[float, tuple[int, int]]] = []
        for idx, inlet_hint in candidate_wires.items():
            cur = masks[idx]
            is_powered_now = visited[idx] == stamp
            if is_powered_now:
                # 現在通電中の配線は、電源側の接続口を維持できる向きを優先
                inlet_mask = 0
                for nidx, outlet, inlet in neighbors[idx]:
                    if (
                        visited[nidx] == stamp
                        and (cur & outlet)
                        and (
                            self.is_plant[nidx]
                            or (masks[nidx] != 0 and (masks[nidx] & inlet))
                        )
                    ):
                        inlet_mask |= outlet
                if inlet_mask == 0:
                    continue
            else:
                inlet_mask = inlet_hint

            for m in orientations[idx]:
                if m == cur or not (m & inlet_mask):
                    continue

                gain = 0.0
                for nidx, outlet, _ in neighbors[idx]:
                    if not (m & outlet):
                        continue
                    # 既に通電中の配線が元から向いていた先は無視
                    if is_powered_now and (cur & outlet):
                        continue
                    if visited[nidx] == stamp:
                        continue

                    if self.fac_kind[nidx] != _NO_FACILITY:
                        for t_score, _, t_idx in top_targets:
                            if t_idx == nidx:
                                gain += t_score * _TARGET_CONNECTION_WEIGHT
                                break
                        else:
                            gain += self.fac_points[nidx] * _OTHER_CONNECTION_WEIGHT
                    elif self.is_wire[nidx]:
                        step_pot = 0.0
                        for t_score, f_i, _ in top_targets:
                            if (
                                fac_dists[f_i][nidx] < fac_dists[f_i][idx]
                                and t_score > step_pot
                            ):
                                step_pot = t_score
                        gain += step_pot * _PATH_PROGRESS_WEIGHT

                if is_powered_now:
                    for nidx, outlet, _ in neighbors[idx]:
                        if (
                            (cur & outlet)
                            and not (m & outlet)
                            and visited[nidx] == stamp
                        ):
                            kind = self.fac_kind[nidx]
                            if kind in (_NORMAL_FACILITY, _EMERGENCY_FACILITY):
                                gain -= (
                                    self.fac_points[nidx]
                                    * min(rem, _CUT_LOOKAHEAD)
                                    * _CUT_WEIGHT
                                )
                            elif (
                                kind == _BATTERY_FACILITY
                                and charge[self.fac_slot[nidx]] == 0
                            ):
                                gain -= (
                                    self.fac_points[nidx]
                                    * min(rem, _BATTERY_CUT_LOOKAHEAD)
                                    * _CUT_WEIGHT
                                )

                if gain > _MIN_MOVE_GAIN:
                    best_moves.append((gain, (idx, m)))

        if not best_moves:
            return None

        best_moves.sort(key=lambda item: item[0], reverse=True)
        if len(best_moves) == 1 or rng.random() < _BEST_MOVE_CHANCE:
            return best_moves[0][1]
        top = best_moves[:_WEIGHTED_MOVE_LIMIT]
        weights = [item[0] for item in top]

        return rng.choices([item[1] for item in top], weights=weights, k=1)[0]


class RolloutSolver(Solver):
    """フロンティア限定候補手に対し、高速な距離誘導型ロールアウトで評価するソルバー。"""

    def __init__(
        self,
        time_budget_sec: float | None = 1.6,
        seed: int | None = 0,
        *,
        early_candidate_limit: int = 10,
        late_candidate_limit: int = 14,
        simulations_per_candidate: int = 8,
    ) -> None:
        """探索量を設定する。時間予算が None なら試行回数だけで探索を打ち切る。"""

        if early_candidate_limit < 1:
            raise ValueError("early_candidate_limit must be positive")
        if late_candidate_limit < 1:
            raise ValueError("late_candidate_limit must be positive")
        if simulations_per_candidate < 1:
            raise ValueError("simulations_per_candidate must be positive")

        self.time_budget_sec = time_budget_sec
        self.rng = Random(seed)

        self.early_candidate_limit = early_candidate_limit
        self.late_candidate_limit = late_candidate_limit
        self.simulations_per_candidate = simulations_per_candidate

    def solve(self, problem: Problem) -> list[Action]:
        """各ターンで候補手をロールアウト評価（UCB1 配分）して操作列を返す。"""

        started = perf_counter()
        fb = _FastBoard(problem)

        masks = list(fb.initial_masks)
        charge = [0] * len(fb.batteries)
        ever = [0] * len(fb.emergencies)
        turn = 0
        score = 0
        actions: list[Action] = []

        while turn < fb.turn_limit:
            rem_turns = fb.turn_limit - turn
            turn_deadline = None
            if self.time_budget_sec is not None:
                elapsed = perf_counter() - started
                rem_budget = max(
                    _MIN_REMAINING_BUDGET_SEC, self.time_budget_sec - elapsed
                )
                turn_deadline = perf_counter() + rem_budget / rem_turns

            cur_stamp, cur_boundary = fb.compute_powered(masks)
            candidates = fb.frontier_moves(masks, cur_stamp, cur_boundary)

            next_states: list[
                tuple[
                    tuple[int, int] | None,
                    list[int],
                    list[int],
                    list[int],
                    int,
                    int,
                    int,
                    list[int],
                ]
            ] = []
            for mv in candidates:
                m2 = list(masks)
                c2 = list(charge)
                e2 = list(ever)
                t2, s2, st2, b2 = fb.step(m2, c2, e2, turn, score, mv)
                next_states.append((mv, m2, c2, e2, t2, s2, st2, b2))

            # 終局まで長い序盤は、各候補に試行を配分できるよう候補数を抑える。
            max_cands = (
                self.early_candidate_limit
                if rem_turns > _EARLY_GAME_REMAINING_TURNS
                else self.late_candidate_limit
            )
            if len(next_states) > max_cands:
                next_states.sort(key=lambda item: (item[5], len(item[7])), reverse=True)
                next_states = next_states[:max_cands]

            n_cand = len(next_states)
            counts = [0] * n_cand
            totals = [0.0] * n_cand
            total_sims = 0

            # 各候補を1回ずつ試し、時間不足の場合も先頭の候補は必ず評価する。
            for idx in range(n_cand):
                if (
                    idx > 0
                    and turn_deadline is not None
                    and perf_counter() >= turn_deadline
                ):
                    break
                _, m2, c2, e2, t2, s2, st2, b2 = next_states[idx]
                val = self._simulate_to_end(fb, m2, c2, e2, t2, s2, st2, b2)
                counts[idx] += 1
                totals[idx] += val
                total_sims += 1

            scale = max(_UCB_MIN_SCORE_SCALE, float(score + _UCB_SCORE_OFFSET))
            # 残りの試行は平均得点が高い候補と、試行が少ない候補に配分する。
            simulation_limit = n_cand * self.simulations_per_candidate
            while total_sims < simulation_limit and (
                turn_deadline is None or perf_counter() < turn_deadline
            ):
                log_n = log(total_sims)
                best_i = 0
                best_ucb = float("-inf")
                for idx in range(n_cand):
                    if counts[idx] == 0:
                        best_i = idx
                        break
                    mean_v = totals[idx] / counts[idx]
                    ucb = mean_v + _UCB_EXPLORATION_WEIGHT * scale * sqrt(
                        log_n / counts[idx]
                    )
                    if ucb > best_ucb:
                        best_ucb = ucb
                        best_i = idx
                _, m2, c2, e2, t2, s2, st2, b2 = next_states[best_i]
                val = self._simulate_to_end(fb, m2, c2, e2, t2, s2, st2, b2)
                counts[best_i] += 1
                totals[best_i] += val
                total_sims += 1

            chosen_idx = max(
                (i for i in range(n_cand) if counts[i] > 0),
                key=lambda i: (totals[i] / counts[i], next_states[i][5]),
                default=0,
            )
            chosen_move = next_states[chosen_idx][0]
            turn, score, _, _ = fb.step(masks, charge, ever, turn, score, chosen_move)

            if chosen_move is None:
                actions.append(Wait())
            else:
                cell_idx, orient = chosen_move
                actions.append(
                    Rotate(cell_idx % fb.width, cell_idx // fb.width, orient)
                )

        return actions

    def _simulate_to_end(
        self,
        fb: _FastBoard,
        masks0: list[int],
        charge0: list[int],
        ever0: list[int],
        turn0: int,
        score0: int,
        stamp0: int,
        boundary0: list[int],
    ) -> float:
        """与えられた状態から終局までプレイアウトして最終得点を返す。"""

        masks = list(masks0)
        charge = list(charge0)
        ever = list(ever0)
        turn = turn0
        score = score0
        stamp = stamp0
        boundary = boundary0

        while turn < fb.turn_limit:
            mv = fb.rollout_policy_move(
                self.rng, masks, charge, ever, turn, stamp, boundary
            )
            turn, score, stamp, boundary = fb.step(masks, charge, ever, turn, score, mv)

        return float(score)
