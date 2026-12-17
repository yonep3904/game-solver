"""通電網からの最短経路と期待収益率に基づく計画的貪欲ソルバー。"""

from __future__ import annotations

from collections import deque

from game_solver.game import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    Action,
    BatteryFacility,
    EmergencyFacility,
    Facility,
    GameEngine,
    PowerPlant,
    Problem,
    Rotate,
    State,
    Wait,
)
from game_solver.game.solver import Solver
from game_solver.game.wire import WireMask, wire_orientations

_DIRS: tuple[tuple[int, int, WireMask, WireMask], ...] = (
    (0, -1, UP, DOWN),
    (1, 0, RIGHT, LEFT),
    (0, 1, DOWN, UP),
    (-1, 0, LEFT, RIGHT),
)


class PathGreedySolver(Solver):
    """未通電・要充電施設への最短回転手数と期待収益率で目標を選ぶ貪欲ソルバー。"""

    def solve(self, problem: Problem) -> list[Action]:
        """各ターンで最も費用対効果の高い目標施設への最初の1手を返す。"""
        engine = GameEngine(problem)
        state = engine.initial_state()
        actions: list[Action] = []
        battery_slot = {pos: idx for idx, pos in enumerate(problem.battery_positions)}
        emergency_slot = {
            pos: idx for idx, pos in enumerate(problem.emergency_positions)
        }

        while not engine.is_terminal(state):
            action = self._choose_action(
                problem, engine, state, battery_slot, emergency_slot
            )
            state = engine.apply_action(state, action)
            actions.append(action)

        return actions

    def _choose_action(
        self,
        problem: Problem,
        engine: GameEngine,
        state: State,
        battery_slot: dict[tuple[int, int], int],
        emergency_slot: dict[tuple[int, int], int],
    ) -> Action:
        """0-1 BFS で全施設への最短手順を求め、期待収益率最大の1手を選ぶ。"""
        width, height = problem.width, problem.height
        rem_turns = problem.turn_limit - state.turn
        current_turn = state.turn
        powered_now = engine.powered_cells(state)

        # (x, y, inlet) -> (rotations, first_rotate_action)
        dist: dict[tuple[int, int, WireMask], int] = {}
        first_act: dict[tuple[int, int, WireMask], Rotate | None] = {}
        dq: deque[tuple[int, int, WireMask]] = deque()

        for y, row in enumerate(problem.board):
            for x, cell in enumerate(row):
                if not isinstance(cell, PowerPlant):
                    continue
                for dx, dy, _, inlet in _DIRS:
                    nx, ny = x + dx, y + dy
                    if not (0 <= nx < width and 0 <= ny < height):
                        continue
                    if state.wire_masks[ny * width + nx] == 0:
                        continue
                    st = (nx, ny, inlet)
                    dist[st] = 0
                    first_act[st] = None
                    dq.appendleft(st)

        # facility_pos -> (rotations, first_action)
        fac_paths: dict[tuple[int, int], tuple[int, Rotate | None]] = {}

        while dq:
            x, y, inlet = dq.popleft()
            d = dist[(x, y, inlet)]
            f_act = first_act[(x, y, inlet)]
            cur_mask = state.wire_masks[y * width + x]
            orients = wire_orientations(cur_mask)

            for dx, dy, outlet, next_inlet in _DIRS:
                if outlet == inlet:
                    continue
                nx, ny = x + dx, y + dy
                if not (0 <= nx < width and 0 <= ny < height):
                    continue
                ncell = problem.board[ny][nx]
                if ncell is None or isinstance(ncell, PowerPlant):
                    continue

                needed = inlet | outlet
                if (cur_mask & needed) == needed:
                    cost = 0
                    step_act = f_act
                else:
                    target_mask = next(
                        (m for m in orients if (m & needed) == needed), None
                    )
                    if target_mask is None:
                        continue
                    cost = 1
                    step_act = f_act if f_act is not None else Rotate(x, y, target_mask)

                nd = d + cost
                if nd > rem_turns:
                    continue

                if state.wire_masks[ny * width + nx] != 0:
                    nst = (nx, ny, next_inlet)
                    prev = dist.get(nst)
                    if prev is None or nd < prev:
                        dist[nst] = nd
                        first_act[nst] = step_act
                        if cost == 0:
                            dq.appendleft(nst)
                        else:
                            dq.append(nst)
                else:
                    fpos = (nx, ny)
                    prev_f = fac_paths.get(fpos)
                    if prev_f is None or nd < prev_f[0]:
                        fac_paths[fpos] = (nd, step_act)

        # 候補となる最初の1手ごとに最大の期待価値を評価する
        best_action: Action = Wait()
        best_value = 0.0
        cut_penalty_cache: dict[Rotate, float] = {}

        for (fx, fy), (k, act) in fac_paths.items():
            if act is None or k == 0 or k > rem_turns:
                continue
            cell = problem.board[fy][fx]
            active_turns = rem_turns - k + 1
            gain = 0.0

            if isinstance(cell, Facility):
                if (fx, fy) in powered_now:
                    continue
                gain = float(cell.points * active_turns)
            elif isinstance(cell, BatteryFacility):
                slot = battery_slot[(fx, fy)]
                charge = state.battery_charge[slot]
                if (fx, fy) in powered_now:
                    continue
                # 充電残量が十分なら後回しにし、枯渇寸前（charge <= k）なら再充電を高く評価する
                if charge > k:
                    continue
                effective_turns = min(active_turns, cell.capacity + 1)
                urgency = 1.6 if charge == 0 else 1.2
                gain = float(cell.points * effective_turns) * urgency
            elif isinstance(cell, EmergencyFacility):
                slot = emergency_slot[(fx, fy)]
                ever = state.emergency_ever_powered[slot]
                if (fx, fy) in powered_now:
                    continue
                gain = float(cell.points * active_turns)
                arrival_turn = current_turn + k
                if not ever and arrival_turn <= cell.deadline:
                    slack = cell.deadline - arrival_turn
                    # 期限が迫っている緊急施設を強く優先する
                    urgency = 1.0 + 1.5 / (1.0 + slack)
                    gain += float(cell.bonus) * urgency
            else:
                continue

            if act not in cut_penalty_cache:
                next_st = engine.apply_action(state, act)
                next_powered = engine.powered_cells(next_st)
                lost_per_turn = 0.0
                for px, py in powered_now:
                    if (px, py) in next_powered:
                        continue
                    pcell = problem.board[py][px]
                    if isinstance(pcell, (Facility, EmergencyFacility)):
                        lost_per_turn += float(pcell.points)
                    elif isinstance(pcell, BatteryFacility):
                        # 蓄電施設は残量0なら即失点、残量ありなら切替コストは小さい
                        if state.battery_charge[battery_slot[(px, py)]] == 0:
                            lost_per_turn += float(pcell.points)
                        else:
                            lost_per_turn += 0.25 * float(pcell.points)
                cut_penalty_cache[act] = lost_per_turn

            penalty = cut_penalty_cache[act] * max(1, active_turns // 2)
            roi = (gain - penalty) / float(k)
            if roi > best_value:
                best_value = roi
                best_action = act

        return best_action
