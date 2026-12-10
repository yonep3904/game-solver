"""有効フロンティア枝刈りとポテンシャル評価関数を用いたビーム探索ソルバー。"""

from __future__ import annotations

from collections import deque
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


class _CompiledBoard:
    """ビーム探索の高速展開とポテンシャル評価のための前計算済み盤面。"""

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
        """対象施設から配線網上の最短ホップ数を求める。"""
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

    def compute_powered(self, masks: bytes) -> tuple[int, list[int]]:
        """通電セルに stamp を付け、未通電隣接を持つ成長境界セル一覧を返す。"""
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

    def candidate_moves(self, masks: bytes, stamp: int) -> list[tuple[int, int] | None]:
        """通電中または通電網に隣接する回転可能配線のみを展開する。"""
        visited = self._visited
        neighbors = self.neighbors
        orientations = self.orientations
        moves: list[tuple[int, int] | None] = []

        for idx in self.rotatable_wires:
            in_frontier = visited[idx] == stamp
            if not in_frontier:
                for nidx, _, _ in neighbors[idx]:
                    if visited[nidx] == stamp and (
                        self.is_plant[nidx] or self.is_wire[nidx]
                    ):
                        in_frontier = True
                        break
            if not in_frontier:
                continue
            cur = masks[idx]
            for m in orientations[idx]:
                if m != cur:
                    moves.append((idx, m))

        moves.append(None)
        return moves

    def apply_and_eval(
        self,
        masks: bytes,
        charge: bytes,
        ever: bytes,
        turn: int,
        total_score: int,
        move: tuple[int, int] | None,
    ) -> tuple[bytes, bytes, bytes, int, float]:
        """1手を適用して次状態とポテンシャル評価値を返す。"""
        if move is None:
            new_masks = masks
        else:
            buf = bytearray(masks)
            buf[move[0]] = move[1]
            new_masks = bytes(buf)

        stamp, boundary = self.compute_powered(new_masks)
        visited = self._visited
        next_turn = turn + 1
        rem = self.turn_limit - next_turn

        new_charge = bytearray(charge)
        new_ever = bytearray(ever)
        pts = 0
        ongoing_pot = 0.0

        for idx, fpts in self.normals:
            if visited[idx] == stamp:
                pts += fpts
                ongoing_pot += fpts * 0.65 * rem

        for slot, (idx, bpts, cap) in enumerate(self.batteries):
            if visited[idx] == stamp:
                new_charge[slot] = cap
                pts += bpts
                # 満充電なら次ターン以降の蓄電分も確定価値として計上
                guaranteed = min(rem, cap)
                ongoing_pot += bpts * (guaranteed + 0.55 * max(0, rem - guaranteed))
            elif new_charge[slot] > 0:
                new_charge[slot] -= 1
                pts += bpts
                guaranteed = min(rem, new_charge[slot])
                ongoing_pot += bpts * guaranteed

        for slot, (idx, epts, deadline, bonus) in enumerate(self.emergencies):
            if visited[idx] == stamp:
                pts += epts
                if not new_ever[slot] and next_turn <= deadline:
                    pts += bonus
                new_ever[slot] = 1
                ongoing_pot += epts * 0.65 * rem

        new_score = total_score + pts

        # 成長境界から未通電・要充電施設への近接ポテンシャルを加算
        reach_pot = 0.0
        if rem > 0 and boundary:
            fac_dists = self.fac_dists
            for f_i, (f_idx, f_kind, f_pts, f_slot) in enumerate(self.all_facilities):
                if visited[f_idx] == stamp:
                    continue
                if f_kind == 2 and new_charge[f_slot] > 1:
                    continue

                d_table = fac_dists[f_i]
                best_d = 999
                for b_idx in boundary:
                    d_val = d_table[b_idx]
                    if d_val < best_d:
                        best_d = d_val
                if best_d > rem:
                    continue

                if f_kind == 1:
                    val = f_pts * (rem - best_d + 1)
                elif f_kind == 2:
                    val = f_pts * min(rem - best_d + 1, 4)
                else:
                    _, _, deadline, bonus = self.emergencies[f_slot]
                    val = f_pts * (rem - best_d + 1)
                    if not new_ever[f_slot] and next_turn + best_d <= deadline:
                        val += bonus * 1.4

                reach_pot += val * (0.42 / (1.0 + 0.65 * best_d))

        eval_score = float(new_score) + ongoing_pot + reach_pot
        return (
            new_masks,
            charge if new_charge == charge else bytes(new_charge),
            ever if new_ever == ever else bytes(new_ever),
            new_score,
            eval_score,
        )


class StrategicBeamSolver(Solver):
    """フロンティア枝刈りと潜在価値評価によるビーム探索ソルバー。"""

    def __init__(self, beam_width: int = 55, time_budget_sec: float = 1.8) -> None:
        """最大ビーム幅と解答時間予算を設定する。"""
        self.beam_width = beam_width
        self.time_budget_sec = time_budget_sec

    def solve(self, problem: Problem) -> list[Action]:
        """ポテンシャル評価と状態統合を用いたビーム探索で操作列を返す。"""
        started = perf_counter()
        cb = _CompiledBoard(problem)

        init_masks = bytes(cb.initial_masks)
        init_charge = bytes(len(cb.batteries))
        init_ever = bytes(len(cb.emergencies))
        init_stamp, _ = cb.compute_powered(init_masks)

        # 各層のエントリ: (masks, charge, ever, total_score, eval_score, parent_idx, move)
        type BeamEntry = tuple[
            bytes, bytes, bytes, int, float, int, tuple[int, int] | None
        ]
        layers: list[list[BeamEntry]] = [
            [(init_masks, init_charge, init_ever, 0, 0.0, -1, None)]
        ]

        for turn in range(cb.turn_limit):
            elapsed = perf_counter() - started
            rem_turns = cb.turn_limit - turn
            # 残り時間に応じてビーム幅を動的に調整し、3秒超過を防ぐ
            rem_budget = self.time_budget_sec - elapsed
            if rem_budget <= 0.05:
                active_width = 1
            elif rem_budget < 0.45:
                active_width = max(4, min(self.beam_width, 12))
            else:
                active_width = max(
                    8,
                    min(
                        self.beam_width,
                        int(
                            self.beam_width * (rem_budget / max(0.2, rem_turns * 0.04))
                        ),
                    ),
                )

            prev_layer = layers[-1][:active_width]
            candidates: dict[tuple[bytes, bytes, bytes], BeamEntry] = {}

            for parent_idx, (masks, charge, ever, total_score, _, _, _) in enumerate(
                prev_layer
            ):
                stamp = init_stamp if turn == 0 else cb.compute_powered(masks)[0]
                for mv in cb.candidate_moves(masks, stamp):
                    nm, nc, ne, ns, nev = cb.apply_and_eval(
                        masks, charge, ever, turn, total_score, mv
                    )
                    key = (nm, nc, ne)
                    existing = candidates.get(key)
                    if existing is None or (ns, nev) > (existing[3], existing[4]):
                        candidates[key] = (nm, nc, ne, ns, nev, parent_idx, mv)

            next_layer = sorted(
                candidates.values(),
                key=lambda entry: (entry[4], entry[3]),
                reverse=True,
            )[: self.beam_width]
            layers.append(next_layer)

        # 最終層は累積得点（total_score）最大のノードから復元する
        last_layer = layers[-1]
        best_idx = max(range(len(last_layer)), key=lambda i: last_layer[i][3])
        actions: list[Action] = []
        idx = best_idx
        for depth in range(len(layers) - 1, 0, -1):
            entry = layers[depth][idx]
            mv = entry[6]
            if mv is None:
                actions.append(Wait())
            else:
                cell_idx, orient = mv
                actions.append(
                    Rotate(cell_idx % cb.width, cell_idx // cb.width, orient)
                )
            idx = entry[5]
        actions.reverse()
        return actions
