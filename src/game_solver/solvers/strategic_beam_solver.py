"""有効フロンティア枝刈りとポテンシャル評価関数を用いたビーム探索ソルバー。"""

from __future__ import annotations

from time import perf_counter
from typing import Final

from game_solver.game import Action, Problem, Rotate, Solver, Wait
from game_solver.solvers._search_board import (
    BATTERY_FACILITY,
    NORMAL_FACILITY,
    UNREACHABLE_DISTANCE,
    SearchAction,
    SearchBoard,
)

# 継続通電と未通電施設の見込みを割り引く評価係数
_POWERED_VALUE_WEIGHT: Final = 0.65
_BATTERY_RECHARGE_WEIGHT: Final = 0.55
_REACHABLE_EMERGENCY_BONUS_WEIGHT: Final = 1.4
_REACHABLE_VALUE_WEIGHT: Final = 0.42
_REACHABLE_DISTANCE_WEIGHT: Final = 0.65

# 残り時間が短くなったときに展開する状態数を絞る
_GREEDY_BUDGET_SEC: Final = 0.05
_NARROW_BEAM_BUDGET_SEC: Final = 0.45
_NARROW_BEAM_MIN_WIDTH: Final = 4
_NARROW_BEAM_MAX_WIDTH: Final = 12
_ADAPTIVE_BEAM_MIN_WIDTH: Final = 8
_MIN_REFERENCE_BUDGET_SEC: Final = 0.2
_REFERENCE_BUDGET_PER_TURN_SEC: Final = 0.04

# ビームの各層の探索ノード。bytes を使用して状態をハッシュ可能にする。
type _BeamEntry = tuple[
    bytes,  # 配線マスク（セル番号順）
    bytes,  # 蓄電残量
    bytes,  # 緊急施設の初回通電記録
    int,  # 累積得点
    float,  # 評価値（累積得点と将来価値）
    int,  # 前の層における親ノードの添字
    SearchAction,  # 親からこのノードへの操作
]

# 同じ配線マスク・蓄電残量・緊急施設の初回通電記録を持つ状態を統合する。
type _StateKey = tuple[bytes, bytes, bytes]

# 1手適用後の (配線マスク, 蓄電残量, 初回通電記録, 累積得点, 評価値)。
type _EvaluatedState = tuple[bytes, bytes, bytes, int, float]


class _BeamBoard(SearchBoard):
    """ビーム探索用の候補手列挙と、状態遷移・評価関数。"""

    def candidate_actions(
        self, wire_masks: bytes, power_stamp: int
    ) -> list[SearchAction]:
        """通電中または通電網に隣接する回転可能配線のみを展開する。"""

        powered_stamps = self.powered_stamps
        neighbors = self.neighbors
        orientations = self.orientations
        actions: list[SearchAction] = []

        for cell_index in self.rotatable_wires:
            in_frontier = powered_stamps[cell_index] == power_stamp
            if not in_frontier:
                for neighbor_index, _, _ in neighbors[cell_index]:
                    if powered_stamps[neighbor_index] == power_stamp and (
                        self.is_power_plant[neighbor_index]
                        or self.is_wire[neighbor_index]
                    ):
                        in_frontier = True
                        break
            if not in_frontier:
                continue
            current_mask = wire_masks[cell_index]
            for orientation in orientations[cell_index]:
                if orientation != current_mask:
                    actions.append((cell_index, orientation))

        actions.append(None)
        return actions

    def apply_and_evaluate(
        self,
        wire_masks: bytes,
        battery_charge: bytes,
        emergency_ever_powered: bytes,
        turn: int,
        total_score: int,
        action: SearchAction,
    ) -> _EvaluatedState:
        """1手を適用して次状態とポテンシャル評価値を返す。"""

        # 元の状態を維持するため、変更が必要な配線マスクだけコピーする。
        if action is None:
            next_wire_masks = wire_masks
        else:
            mask_buffer = bytearray(wire_masks)
            mask_buffer[action[0]] = action[1]
            next_wire_masks = bytes(mask_buffer)

        power_stamp, boundary_cells = self.compute_powered(next_wire_masks)
        powered_stamps = self.powered_stamps
        next_turn = turn + 1
        remaining_turns = self.turn_limit - next_turn

        # 将来の継続得点も評価するため、状態遷移と同時に潜在価値を集計する。
        next_battery_charge = bytearray(battery_charge)
        next_emergency_ever_powered = bytearray(emergency_ever_powered)
        turn_points = 0
        ongoing_potential = 0.0

        for cell_index, points in self.normal_facilities:
            if powered_stamps[cell_index] == power_stamp:
                turn_points += points
                ongoing_potential += points * _POWERED_VALUE_WEIGHT * remaining_turns

        for slot, (cell_index, points, capacity) in enumerate(self.battery_facilities):
            if powered_stamps[cell_index] == power_stamp:
                next_battery_charge[slot] = capacity
                turn_points += points
                # 満充電なら次ターン以降の蓄電分も確定価値として計上
                guaranteed = min(remaining_turns, capacity)
                ongoing_potential += points * (
                    guaranteed
                    + _BATTERY_RECHARGE_WEIGHT * max(0, remaining_turns - guaranteed)
                )
            elif next_battery_charge[slot] > 0:
                next_battery_charge[slot] -= 1
                turn_points += points
                guaranteed = min(remaining_turns, next_battery_charge[slot])
                ongoing_potential += points * guaranteed

        for slot, (cell_index, points, deadline, bonus) in enumerate(
            self.emergency_facilities
        ):
            if powered_stamps[cell_index] == power_stamp:
                turn_points += points
                if not next_emergency_ever_powered[slot] and next_turn <= deadline:
                    turn_points += bonus
                next_emergency_ever_powered[slot] = 1
                ongoing_potential += points * _POWERED_VALUE_WEIGHT * remaining_turns

        next_total_score = total_score + turn_points

        # 成長境界から未通電・要充電施設への近接ポテンシャルを加算
        reachable_potential = 0.0
        if remaining_turns > 0 and boundary_cells:
            facility_distances = self.facility_distances
            for facility_index, (cell_index, kind, points, slot) in enumerate(
                self.all_facilities
            ):
                if powered_stamps[cell_index] == power_stamp:
                    continue
                if kind == BATTERY_FACILITY and next_battery_charge[slot] > 1:
                    continue

                distance_table = facility_distances[facility_index]
                nearest_distance = UNREACHABLE_DISTANCE
                for boundary_index in boundary_cells:
                    distance = distance_table[boundary_index]
                    if distance < nearest_distance:
                        nearest_distance = distance
                if nearest_distance > remaining_turns:
                    continue

                if kind == NORMAL_FACILITY:
                    value = points * (remaining_turns - nearest_distance + 1)
                elif kind == BATTERY_FACILITY:
                    value = points * min(remaining_turns - nearest_distance + 1, 4)
                else:
                    _, _, deadline, bonus = self.emergency_facilities[slot]
                    value = points * (remaining_turns - nearest_distance + 1)
                    if (
                        not next_emergency_ever_powered[slot]
                        and next_turn + nearest_distance <= deadline
                    ):
                        value += bonus * _REACHABLE_EMERGENCY_BONUS_WEIGHT

                reachable_potential += value * (
                    _REACHABLE_VALUE_WEIGHT
                    / (1.0 + _REACHABLE_DISTANCE_WEIGHT * nearest_distance)
                )

        # 実得点と潜在価値を合算し、次の層へ残す候補の優先順位を決める。
        evaluation_score = (
            float(next_total_score) + ongoing_potential + reachable_potential
        )
        return (
            next_wire_masks,
            battery_charge
            if next_battery_charge == battery_charge
            else bytes(next_battery_charge),
            emergency_ever_powered
            if next_emergency_ever_powered == emergency_ever_powered
            else bytes(next_emergency_ever_powered),
            next_total_score,
            evaluation_score,
        )


class StrategicBeamSolver(Solver):
    """フロンティア枝刈りと潜在価値評価によるビーム探索ソルバー。"""

    def __init__(
        self, beam_width: int = 55, time_budget_sec: float | None = 1.8
    ) -> None:
        """最大ビーム幅と解答時間予算を設定する。予算が None なら幅を固定する。"""

        if beam_width < 1:
            raise ValueError("beam_width must be positive")

        self.beam_width = beam_width
        self.time_budget_sec = time_budget_sec

    def solve(self, problem: Problem) -> list[Action]:
        """ポテンシャル評価と状態統合を用いたビーム探索で操作列を返す。"""

        started = perf_counter()
        board = _BeamBoard(problem)

        initial_wire_masks = bytes(board.initial_wire_masks)
        initial_battery_charge = bytes(len(board.battery_facilities))
        initial_emergency_ever_powered = bytes(len(board.emergency_facilities))
        initial_power_stamp, _ = board.compute_powered(initial_wire_masks)

        # layers[turn] はそのターンまでに残したビーム。親への参照で操作列を復元する。
        layers: list[list[_BeamEntry]] = [
            [
                (
                    initial_wire_masks,
                    initial_battery_charge,
                    initial_emergency_ever_powered,
                    0,
                    0.0,
                    -1,
                    None,
                )
            ]
        ]

        for turn in range(board.turn_limit):
            active_width = self._active_width(started, board.turn_limit - turn)

            # 同じ配線・充電・緊急施設の状態に達した経路は、得点が最も高いものを残す。
            previous_layer = layers[-1][:active_width]
            candidates: dict[_StateKey, _BeamEntry] = {}

            for parent_index, (
                wire_masks,
                battery_charge,
                emergency_ever_powered,
                total_score,
                _,
                _,
                _,
            ) in enumerate(previous_layer):
                power_stamp = (
                    initial_power_stamp
                    if turn == 0
                    else board.compute_powered(wire_masks)[0]
                )
                for action in board.candidate_actions(wire_masks, power_stamp):
                    (
                        next_wire_masks,
                        next_battery_charge,
                        next_emergency_ever_powered,
                        next_total_score,
                        next_evaluation_score,
                    ) = board.apply_and_evaluate(
                        wire_masks,
                        battery_charge,
                        emergency_ever_powered,
                        turn,
                        total_score,
                        action,
                    )
                    key = (
                        next_wire_masks,
                        next_battery_charge,
                        next_emergency_ever_powered,
                    )
                    existing = candidates.get(key)
                    if existing is None or (next_total_score, next_evaluation_score) > (
                        existing[3],
                        existing[4],
                    ):
                        candidates[key] = (
                            next_wire_masks,
                            next_battery_charge,
                            next_emergency_ever_powered,
                            next_total_score,
                            next_evaluation_score,
                            parent_index,
                            action,
                        )

            # 評価値、累積得点の順で候補を比較し、次の層の幅を制限する。
            next_layer = sorted(
                candidates.values(),
                key=lambda entry: (entry[4], entry[3]),
                reverse=True,
            )[: self.beam_width]
            layers.append(next_layer)

        # 最終層は累積得点（total_score）最大のノードから復元する
        last_layer = layers[-1]
        best_entry_index = max(range(len(last_layer)), key=lambda i: last_layer[i][3])
        actions: list[Action] = []
        entry_index = best_entry_index
        for depth in range(len(layers) - 1, 0, -1):
            entry = layers[depth][entry_index]
            action = entry[6]
            if action is None:
                actions.append(Wait())
            else:
                cell_index, orientation = action
                actions.append(
                    Rotate(
                        cell_index % board.width, cell_index // board.width, orientation
                    )
                )
            entry_index = entry[5]
        actions.reverse()
        return actions

    def _active_width(self, started: float, remaining_turns: int) -> int:
        if self.time_budget_sec is None:
            return self.beam_width

        remaining_budget = self.time_budget_sec - (perf_counter() - started)
        if remaining_budget <= _GREEDY_BUDGET_SEC:
            return 1
        if remaining_budget < _NARROW_BEAM_BUDGET_SEC:
            return max(
                _NARROW_BEAM_MIN_WIDTH, min(self.beam_width, _NARROW_BEAM_MAX_WIDTH)
            )

        reference_budget = max(
            _MIN_REFERENCE_BUDGET_SEC,
            remaining_turns * _REFERENCE_BUDGET_PER_TURN_SEC,
        )
        scaled_width = int(self.beam_width * (remaining_budget / reference_budget))
        return max(_ADAPTIVE_BEAM_MIN_WIDTH, min(self.beam_width, scaled_width))
