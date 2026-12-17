"""フロンティア枝刈りと高速距離誘導モンテカルロ・ロールアウトによる探索ソルバー。"""

from __future__ import annotations

from collections import deque
from math import log, sqrt
from random import Random
from time import perf_counter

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
    Wait,
    Wire,
)
from game_solver.game.solver import Solver
from game_solver.game.wire import WireMask, wire_orientations

_DIRS: tuple[tuple[int, int, WireMask, WireMask], ...] = (
    (0, -1, UP, DOWN),
    (1, 0, RIGHT, LEFT),
    (0, 1, DOWN, UP),
    (-1, 0, LEFT, RIGHT),
)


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

        # kind: 0=なし, 1=通常, 2=蓄電, 3=緊急
        self.fac_kind = [0] * self.size
        self.fac_points = [0] * self.size
        self.fac_slot = [-1] * self.size

        self.plants: list[int] = []
        self.normals: list[tuple[int, int]] = []
        self.batteries: list[tuple[int, int, int]] = []
        self.emergencies: list[tuple[int, int, int, int]] = []
        self.all_facilities: list[tuple[int, int, int, int]] = []
        self.neighbors: list[tuple[tuple[int, int, int], ...]] = [
            () for _ in range(self.size)
        ]

        bat_map = {pos: i for i, pos in enumerate(problem.battery_positions)}
        emg_map = {pos: i for i, pos in enumerate(problem.emergency_positions)}

        for y, row in enumerate(problem.board):
            for x, cell in enumerate(row):
                idx = y * self.width + x
                if isinstance(cell, PowerPlant):
                    self.is_plant[idx] = True
                    self.plants.append(idx)
                elif isinstance(cell, Wire):
                    self.is_wire[idx] = True
                    self.initial_masks[idx] = cell.initial_mask
                    orients = wire_orientations(cell.initial_mask)
                    self.orientations[idx] = orients
                    if len(orients) > 1:
                        self.rotatable_wires.append(idx)
                elif isinstance(cell, Facility):
                    self.fac_kind[idx] = 1
                    self.fac_points[idx] = cell.points
                    self.normals.append((idx, cell.points))
                    self.all_facilities.append((idx, 1, cell.points, -1))
                elif isinstance(cell, BatteryFacility):
                    slot = bat_map[(x, y)]
                    self.fac_kind[idx] = 2
                    self.fac_points[idx] = cell.points
                    self.fac_slot[idx] = slot
                    self.all_facilities.append((idx, 2, cell.points, slot))
                elif isinstance(cell, EmergencyFacility):
                    slot = emg_map[(x, y)]
                    self.fac_kind[idx] = 3
                    self.fac_points[idx] = cell.points
                    self.fac_slot[idx] = slot
                    self.all_facilities.append((idx, 3, cell.points, slot))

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
                for dx, dy, outlet, inlet in _DIRS:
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
        inf = 999
        d = [inf] * self.size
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
            if f_kind == 1:
                val = float(f_pts * rem)
            elif f_kind == 2:
                if charge[f_slot] > 1:
                    continue
                val = float(f_pts * min(rem, 5) * (1.8 if charge[f_slot] == 0 else 1.2))
            else:
                _, _, deadline, bonus = self.emergencies[f_slot]
                val = float(f_pts * rem)
                if not ever[f_slot] and turn + 1 <= deadline:
                    val += float(bonus) * (1.3 + 1.5 / (1.0 + deadline - turn))

            d_table = fac_dists[f_i]
            best_d = 999
            for u in boundary:
                du = d_table[u]
                if du < best_d:
                    best_d = du
            if best_d <= rem + 1:
                scored_targets.append((val / (1.0 + 1.2 * best_d), f_i, f_idx))

        if not scored_targets:
            return None

        scored_targets.sort(key=lambda t: t[0], reverse=True)
        top_targets = scored_targets[:4]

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
                    if self.fac_kind[nidx] != 0:
                        for t_score, _, t_idx in top_targets:
                            if t_idx == nidx:
                                gain += t_score * 3.0
                                break
                        else:
                            gain += self.fac_points[nidx] * 2.0
                    elif self.is_wire[nidx]:
                        step_pot = 0.0
                        for t_score, f_i, _ in top_targets:
                            if (
                                fac_dists[f_i][nidx] < fac_dists[f_i][idx]
                                and t_score > step_pot
                            ):
                                step_pot = t_score
                        gain += step_pot * 1.4

                if is_powered_now:
                    for nidx, outlet, _ in neighbors[idx]:
                        if (
                            (cur & outlet)
                            and not (m & outlet)
                            and visited[nidx] == stamp
                        ):
                            kind = self.fac_kind[nidx]
                            if kind in (1, 3):
                                gain -= self.fac_points[nidx] * min(rem, 5) * 0.7
                            elif kind == 2 and charge[self.fac_slot[nidx]] == 0:
                                gain -= self.fac_points[nidx] * min(rem, 4) * 0.7

                if gain > 0.1:
                    best_moves.append((gain, (idx, m)))

        if not best_moves:
            return None

        best_moves.sort(key=lambda item: item[0], reverse=True)
        if len(best_moves) == 1 or rng.random() < 0.72:
            return best_moves[0][1]
        top = best_moves[: min(3, len(best_moves))]
        weights = [item[0] for item in top]
        return rng.choices([item[1] for item in top], weights=weights, k=1)[0]


class RolloutSolver(Solver):
    """フロンティア限定候補手に対し、高速な距離誘導型ロールアウトで評価するソルバー。"""

    def __init__(self, time_budget_sec: float = 1.6, seed: int = 0) -> None:
        """解答時間予算と乱数シードを設定する。"""
        self.time_budget_sec = time_budget_sec
        self.seed = seed

    def solve(self, problem: Problem) -> list[Action]:
        """各ターンで候補手をロールアウト評価（UCB1 配分）して操作列を返す。"""
        started = perf_counter()
        rng = Random(self.seed)
        fb = _FastBoard(problem)

        masks = list(fb.initial_masks)
        charge = [0] * len(fb.batteries)
        ever = [0] * len(fb.emergencies)
        turn = 0
        score = 0
        actions: list[Action] = []

        while turn < fb.turn_limit:
            rem_turns = fb.turn_limit - turn
            elapsed = perf_counter() - started
            rem_budget = max(0.002, self.time_budget_sec - elapsed)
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

            # 序盤は1手あたり候補を上位10〜14手に絞って全候補に複数回ロールアウトが回るようにする
            max_cands = 10 if rem_turns > 18 else 14
            if len(next_states) > max_cands:
                next_states.sort(key=lambda item: (item[5], len(item[7])), reverse=True)
                next_states = next_states[:max_cands]

            n_cand = len(next_states)
            counts = [0] * n_cand
            totals = [0.0] * n_cand
            total_sims = 0

            for idx in range(n_cand):
                if idx > 0 and perf_counter() >= turn_deadline:
                    break
                _, m2, c2, e2, t2, s2, st2, b2 = next_states[idx]
                val = self._simulate_to_end(fb, rng, m2, c2, e2, t2, s2, st2, b2)
                counts[idx] += 1
                totals[idx] += val
                total_sims += 1

            scale = max(120.0, float(score + 300))
            while perf_counter() < turn_deadline and total_sims < n_cand * 8:
                log_n = log(total_sims)
                best_i = 0
                best_ucb = -1e18
                for idx in range(n_cand):
                    if counts[idx] == 0:
                        best_i = idx
                        break
                    mean_v = totals[idx] / counts[idx]
                    ucb = mean_v + 0.3 * scale * sqrt(log_n / counts[idx])
                    if ucb > best_ucb:
                        best_ucb = ucb
                        best_i = idx
                _, m2, c2, e2, t2, s2, st2, b2 = next_states[best_i]
                val = self._simulate_to_end(fb, rng, m2, c2, e2, t2, s2, st2, b2)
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
        rng: Random,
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
            mv = fb.rollout_policy_move(rng, masks, charge, ever, turn, stamp, boundary)
            turn, score, stamp, boundary = fb.step(masks, charge, ever, turn, score, mv)

        return float(score)
