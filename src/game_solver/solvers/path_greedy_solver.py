"""通電網からの最短経路と期待収益率に基づく計画的貪欲ソルバー。"""

from __future__ import annotations

from collections import deque
from types import NoneType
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
    GameEngine,
    PowerPlant,
    Problem,
    Rotate,
    Solver,
    State,
    Wait,
)
from game_solver.game.wire import WireMask, wire_orientations

# (dx, dy, 現在のセルから出るポート, 隣接セルに入るポート)
_DIRECTIONS: Final = (
    (0, -1, UP, DOWN),
    (1, 0, RIGHT, LEFT),
    (0, 1, DOWN, UP),
    (-1, 0, LEFT, RIGHT),
)

_EMPTY_BATTERY_URGENCY: Final = 1.6
_LOW_BATTERY_URGENCY: Final = 1.2
_EMERGENCY_URGENCY_WEIGHT: Final = 1.5
_CHARGED_BATTERY_CUT_WEIGHT: Final = 0.25
_CUT_PENALTY_TURN_DIVISOR: Final = 2


class PathGreedySolver(Solver):
    """未通電・要充電施設への最短回転手数と期待収益率で目標を選ぶ貪欲ソルバー。"""

    def solve(self, problem: Problem) -> list[Action]:
        """各ターンで最も費用対効果の高い目標施設への最初の1手を返す。"""

        engine = GameEngine(problem)
        state = engine.initial_state()
        actions: list[Action] = []

        battery_slots = {
            position: slot for slot, position in enumerate(problem.battery_positions)
        }
        emergency_slots = {
            position: slot for slot, position in enumerate(problem.emergency_positions)
        }

        while not engine.is_terminal(state):
            action = self._choose_action(
                problem, engine, state, battery_slots, emergency_slots
            )
            state = engine.apply_action(state, action)
            actions.append(action)

        return actions

    def _choose_action(
        self,
        problem: Problem,
        engine: GameEngine,
        state: State,
        battery_slots: dict[tuple[int, int], int],
        emergency_slots: dict[tuple[int, int], int],
    ) -> Action:
        """0-1 BFS で全施設への最短手順を求め、期待収益率最大の1手を選ぶ。"""

        width, height = problem.width, problem.height
        remaining_turns = problem.turn_limit - state.turn
        current_turn = state.turn
        powered_cells = engine.powered_cells(state)

        # 探索状態は (配線の x, 配線の y, 給電側のポート)。
        # 各状態について最小回転コストと、そこへ至る経路の最初の回転を記録する。
        # 発電所の隣から回転コスト 0 で探索する。
        state_costs: dict[tuple[int, int, WireMask], int] = {}
        first_actions: dict[tuple[int, int, WireMask], Rotate | None] = {}
        queue: deque[tuple[int, int, WireMask]] = deque()

        for y, row in enumerate(problem.board):
            for x, cell in enumerate(row):
                if not isinstance(cell, PowerPlant):
                    continue

                for dx, dy, _, inlet in _DIRECTIONS:
                    nx, ny = x + dx, y + dy
                    if not (0 <= nx < width and 0 <= ny < height):
                        continue
                    if state.wire_masks[ny * width + nx] == 0:
                        continue

                    search_state = (nx, ny, inlet)
                    state_costs[search_state] = 0
                    first_actions[search_state] = None
                    queue.appendleft(search_state)

        # 施設の座標 -> (復旧までの回転コスト, 経路上の最初の回転操作)
        facility_paths: dict[tuple[int, int], tuple[int, Rotate | None]] = {}

        while queue:
            x, y, inlet = queue.popleft()
            current_cost = state_costs[(x, y, inlet)]
            first_action = first_actions[(x, y, inlet)]
            current_mask = state.wire_masks[y * width + x]
            orientations = wire_orientations(current_mask)

            for dx, dy, outlet, next_inlet in _DIRECTIONS:
                if outlet == inlet:
                    continue

                nx, ny = x + dx, y + dy
                if not (0 <= nx < width and 0 <= ny < height):
                    continue

                neighbor = problem.board[ny][nx]
                if isinstance(neighbor, (NoneType, PowerPlant)):
                    continue

                # 給電側と進行先の両方に開く向きが必要。現状の向きなら回転は不要。
                required_ports = inlet | outlet
                if (current_mask & required_ports) == required_ports:
                    cost = 0
                    next_first_action = first_action
                else:
                    target_mask = next(
                        (
                            m
                            for m in orientations
                            if (m & required_ports) == required_ports
                        ),
                        None,
                    )
                    if target_mask is None:
                        continue
                    cost = 1
                    next_first_action = (
                        first_action
                        if first_action is not None
                        else Rotate(x, y, target_mask)
                    )

                next_cost = current_cost + cost
                if next_cost > remaining_turns:
                    continue

                # 回転コスト0の遷移はキューの先頭、コスト1の遷移は末尾に積む。
                if state.wire_masks[ny * width + nx] != 0:
                    next_state = (nx, ny, next_inlet)
                    previous_cost = state_costs.get(next_state)
                    if previous_cost is None or next_cost < previous_cost:
                        state_costs[next_state] = next_cost
                        first_actions[next_state] = next_first_action
                        if cost == 0:
                            queue.appendleft(next_state)
                        else:
                            queue.append(next_state)
                else:
                    facility_position = (nx, ny)
                    previous_path = facility_paths.get(facility_position)
                    if previous_path is None or next_cost < previous_path[0]:
                        facility_paths[facility_position] = (
                            next_cost,
                            next_first_action,
                        )

        # 各目標施設の復旧に必要な手数と、復旧後の収益、初手による停電の損失を評価する。
        best_action: Action = Wait()
        best_value = 0.0
        cut_penalty_cache: dict[Rotate, float] = {}

        for (fx, fy), (rotation_cost, action) in facility_paths.items():
            if action is None or rotation_cost == 0 or rotation_cost > remaining_turns:
                continue
            if (fx, fy) in powered_cells:
                continue

            cell = problem.board[fy][fx]
            active_turns = remaining_turns - rotation_cost + 1

            match cell:
                case Facility(points=points):
                    gain = float(points * active_turns)

                case BatteryFacility(points=points, capacity=capacity):
                    slot = battery_slots[(fx, fy)]
                    remaining_charge = state.battery_charge[slot]
                    # 充電残量が十分なら後回しにし、枯渇寸前（remaining_charge <= rotation_cost）なら再充電を高く評価する
                    if remaining_charge > rotation_cost:
                        continue

                    effective_turns = min(active_turns, capacity + 1)
                    urgency = (
                        _EMPTY_BATTERY_URGENCY
                        if remaining_charge == 0
                        else _LOW_BATTERY_URGENCY
                    )
                    gain = float(points * effective_turns) * urgency

                case EmergencyFacility(points=points, deadline=deadline, bonus=bonus):
                    slot = emergency_slots[(fx, fy)]
                    has_been_powered = state.emergency_ever_powered[slot]
                    gain = float(points * active_turns)
                    arrival_turn = current_turn + rotation_cost

                    if not has_been_powered and arrival_turn <= deadline:
                        slack = deadline - arrival_turn
                        # 期限が迫っている緊急施設を強く優先する
                        urgency = 1.0 + _EMERGENCY_URGENCY_WEIGHT / (1.0 + slack)
                        gain += float(bonus) * urgency

                case _:
                    continue

            # 同じ初手で失う通電は、目標施設が違っても一度だけ計算する。
            if action not in cut_penalty_cache:
                next_state = engine.apply_action(state, action)
                next_powered_cells = engine.powered_cells(next_state)
                lost_per_turn = 0.0

                for px, py in powered_cells:
                    if (px, py) in next_powered_cells:
                        continue

                    match problem.board[py][px]:
                        case Facility(points=points) | EmergencyFacility(points=points):
                            lost_per_turn += float(points)

                        case BatteryFacility(points=points):
                            # 蓄電施設は残量0なら即失点、残量ありなら切替コストは小さい
                            if state.battery_charge[battery_slots[(px, py)]] == 0:
                                lost_per_turn += float(points)
                            else:
                                lost_per_turn += _CHARGED_BATTERY_CUT_WEIGHT * points

                cut_penalty_cache[action] = lost_per_turn

            penalty = cut_penalty_cache[action] * max(
                1, active_turns // _CUT_PENALTY_TURN_DIVISOR
            )
            expected_return_per_rotation = (gain - penalty) / float(rotation_cost)
            if expected_return_per_rotation > best_value:
                best_value = expected_return_per_rotation
                best_action = action

        return best_action
