"""フロンティア枝刈りと高速距離誘導モンテカルロ・ロールアウトによる探索ソルバー。"""

from __future__ import annotations

from math import log, sqrt
from random import Random
from time import perf_counter
from typing import Final

from game_solver.game import Action, Problem, Rotate, Solver, Wait
from game_solver.solvers._search_board import (
    BATTERY_FACILITY,
    EMERGENCY_FACILITY,
    NO_FACILITY,
    NORMAL_FACILITY,
    UNREACHABLE_DISTANCE,
    SearchAction,
    SearchBoard,
)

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


# 候補手を1回適用した直後の情報。各リストはその候補専用のコピー。
type _CandidateState = tuple[
    SearchAction,  # この状態へ至る操作
    list[int],  # 配線マスク（セル番号順）
    list[int],  # 蓄電残量
    list[int],  # 緊急施設の初回通電記録
    int,  # ターン
    int,  # 累積得点
    int,  # 通電スタンプ
    list[int],  # 境界セル番号の一覧
]


class _RolloutBoard(SearchBoard):
    """ロールアウト用の状態遷移と、距離に基づく確率的な候補手選択。"""

    def apply_action(
        self,
        wire_masks: list[int],
        battery_charge: list[int],
        emergency_ever_powered: list[int],
        turn: int,
        total_score: int,
        action: SearchAction,
    ) -> tuple[int, int, int, list[int]]:
        """状態配列をその場で更新し、ターン・累積得点・通電スタンプ・境界セル一覧を返す。"""

        if action is not None:
            wire_masks[action[0]] = action[1]

        power_stamp, boundary_cells = self.compute_powered(wire_masks)
        powered_stamps = self.powered_stamps
        turn += 1
        turn_points = 0

        for cell_index, points in self.normal_facilities:
            if powered_stamps[cell_index] == power_stamp:
                turn_points += points

        for slot, (cell_index, points, capacity) in enumerate(self.battery_facilities):
            if powered_stamps[cell_index] == power_stamp:
                battery_charge[slot] = capacity
                turn_points += points
            elif battery_charge[slot] > 0:
                battery_charge[slot] -= 1
                turn_points += points

        for slot, (cell_index, points, deadline, bonus) in enumerate(
            self.emergency_facilities
        ):
            if powered_stamps[cell_index] == power_stamp:
                turn_points += points
                if not emergency_ever_powered[slot] and turn <= deadline:
                    turn_points += bonus
                emergency_ever_powered[slot] = 1

        return turn, total_score + turn_points, power_stamp, boundary_cells

    def candidate_actions(
        self, wire_masks: list[int], power_stamp: int, boundary_cells: list[int]
    ) -> list[SearchAction]:
        """通電境界とそれに隣接する未通電配線のみを候補手にする。"""

        orientations = self.orientations
        neighbors = self.neighbors
        powered_stamps = self.powered_stamps
        frontier_wires: set[int] = set()

        for boundary_index in boundary_cells:
            if self.is_wire[boundary_index] and len(orientations[boundary_index]) > 1:
                frontier_wires.add(boundary_index)
            for neighbor_index, _, _ in neighbors[boundary_index]:
                if (
                    powered_stamps[neighbor_index] != power_stamp
                    and self.is_wire[neighbor_index]
                    and len(orientations[neighbor_index]) > 1
                ):
                    frontier_wires.add(neighbor_index)

        actions: list[SearchAction] = []
        for cell_index in frontier_wires:
            current_mask = wire_masks[cell_index]
            for orientation in orientations[cell_index]:
                if orientation != current_mask:
                    actions.append((cell_index, orientation))
        actions.append(None)
        return actions

    def choose_rollout_action(
        self,
        rng: Random,
        wire_masks: list[int],
        battery_charge: list[int],
        emergency_ever_powered: list[int],
        turn: int,
        power_stamp: int,
        boundary_cells: list[int],
    ) -> SearchAction:
        """境界セルのみを走査する高速確率的方策で次の1手を選ぶ。"""

        powered_stamps = self.powered_stamps
        neighbors = self.neighbors
        orientations = self.orientations
        remaining_turns = self.turn_limit - turn
        facility_distances = self.facility_distances

        # 価値の高い未通電（または要充電）ターゲットを上位4件に絞る
        # (距離を考慮した評価値, 施設一覧の添字, セル番号)
        scored_targets: list[tuple[float, int, int]] = []
        for facility_index, (cell_index, kind, points, slot) in enumerate(
            self.all_facilities
        ):
            if powered_stamps[cell_index] == power_stamp:
                continue
            if kind == NORMAL_FACILITY:
                value = float(points * remaining_turns)
            elif kind == BATTERY_FACILITY:
                if battery_charge[slot] > 1:
                    continue
                value = float(
                    points
                    * min(remaining_turns, _BATTERY_LOOKAHEAD)
                    * (
                        _EMPTY_BATTERY_WEIGHT
                        if battery_charge[slot] == 0
                        else _LOW_BATTERY_WEIGHT
                    )
                )
            else:
                _, _, deadline, bonus = self.emergency_facilities[slot]
                value = float(points * remaining_turns)
                if not emergency_ever_powered[slot] and turn + 1 <= deadline:
                    value += float(bonus) * (
                        _EMERGENCY_BONUS_WEIGHT
                        + _EMERGENCY_URGENCY_WEIGHT / (1.0 + deadline - turn)
                    )

            distance_table = facility_distances[facility_index]
            nearest_distance = UNREACHABLE_DISTANCE
            for boundary_index in boundary_cells:
                distance = distance_table[boundary_index]
                if distance < nearest_distance:
                    nearest_distance = distance
            if nearest_distance <= remaining_turns + 1:
                scored_targets.append(
                    (
                        value / (1.0 + _TARGET_DISTANCE_WEIGHT * nearest_distance),
                        facility_index,
                        cell_index,
                    )
                )

        if not scored_targets:
            return None

        scored_targets.sort(key=lambda target: target[0], reverse=True)
        top_targets = scored_targets[:_TARGET_LIMIT]

        # 境界から1手動かせる配線だけを集める
        # 回転候補のセル番号 -> 通電元につながり得るポートのマスク
        candidate_wires: dict[int, int] = {}
        for boundary_index in boundary_cells:
            if self.is_wire[boundary_index] and len(orientations[boundary_index]) > 1:
                # 既に通電中なので接続元（給電側）の向きを保つため全方向計算は後段で行う
                candidate_wires.setdefault(boundary_index, 0)
            for neighbor_index, outlet, inlet in neighbors[boundary_index]:
                if (
                    powered_stamps[neighbor_index] != power_stamp
                    and self.is_wire[neighbor_index]
                    and len(orientations[neighbor_index]) > 1
                    and (
                        not self.is_wire[boundary_index]
                        or (wire_masks[boundary_index] & outlet)
                    )
                ):
                    candidate_wires[neighbor_index] = (
                        candidate_wires.get(neighbor_index, 0) | inlet
                    )

        # (予想利得, (回転するセル番号, 回転後の配線マスク))
        scored_actions: list[tuple[float, tuple[int, int]]] = []
        for cell_index, possible_inlets in candidate_wires.items():
            current_mask = wire_masks[cell_index]
            is_powered_now = powered_stamps[cell_index] == power_stamp
            if is_powered_now:
                # 現在通電中の配線は、電源側の接続口を維持できる向きを優先
                inlet_mask = 0
                for neighbor_index, outlet, inlet in neighbors[cell_index]:
                    if (
                        powered_stamps[neighbor_index] == power_stamp
                        and (current_mask & outlet)
                        and (
                            self.is_power_plant[neighbor_index]
                            or (
                                wire_masks[neighbor_index] != 0
                                and (wire_masks[neighbor_index] & inlet)
                            )
                        )
                    ):
                        inlet_mask |= outlet
                if inlet_mask == 0:
                    continue
            else:
                inlet_mask = possible_inlets

            for orientation in orientations[cell_index]:
                if orientation == current_mask or not (orientation & inlet_mask):
                    continue

                # 新規通電先や目標への接近による利得を見積もる。
                gain = 0.0
                for neighbor_index, outlet, _ in neighbors[cell_index]:
                    if not (orientation & outlet):
                        continue
                    # 既に通電中の配線が元から向いていた先は無視
                    if is_powered_now and (current_mask & outlet):
                        continue
                    if powered_stamps[neighbor_index] == power_stamp:
                        continue

                    if self.facility_kinds[neighbor_index] != NO_FACILITY:
                        for target_score, _, target_index in top_targets:
                            if target_index == neighbor_index:
                                gain += target_score * _TARGET_CONNECTION_WEIGHT
                                break
                        else:
                            gain += (
                                self.facility_points[neighbor_index]
                                * _OTHER_CONNECTION_WEIGHT
                            )
                    elif self.is_wire[neighbor_index]:
                        progress_value = 0.0
                        for target_score, facility_index, _ in top_targets:
                            if (
                                facility_distances[facility_index][neighbor_index]
                                < facility_distances[facility_index][cell_index]
                                and target_score > progress_value
                            ):
                                progress_value = target_score
                        gain += progress_value * _PATH_PROGRESS_WEIGHT

                # 既に通電中の施設を切り離す場合、失う見込みの得点を差し引く。
                if is_powered_now:
                    for neighbor_index, outlet, _ in neighbors[cell_index]:
                        if (
                            (current_mask & outlet)
                            and not (orientation & outlet)
                            and powered_stamps[neighbor_index] == power_stamp
                        ):
                            kind = self.facility_kinds[neighbor_index]
                            if kind in (NORMAL_FACILITY, EMERGENCY_FACILITY):
                                gain -= (
                                    self.facility_points[neighbor_index]
                                    * min(remaining_turns, _CUT_LOOKAHEAD)
                                    * _CUT_WEIGHT
                                )
                            elif (
                                kind == BATTERY_FACILITY
                                and battery_charge[self.facility_slots[neighbor_index]]
                                == 0
                            ):
                                gain -= (
                                    self.facility_points[neighbor_index]
                                    * min(remaining_turns, _BATTERY_CUT_LOOKAHEAD)
                                    * _CUT_WEIGHT
                                )

                if gain > _MIN_MOVE_GAIN:
                    scored_actions.append((gain, (cell_index, orientation)))

        if not scored_actions:
            return None

        scored_actions.sort(key=lambda item: item[0], reverse=True)
        if len(scored_actions) == 1 or rng.random() < _BEST_MOVE_CHANCE:
            return scored_actions[0][1]
        top = scored_actions[:_WEIGHTED_MOVE_LIMIT]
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
        board = _RolloutBoard(problem)

        wire_masks = list(board.initial_wire_masks)
        battery_charge = [0] * len(board.battery_facilities)
        emergency_ever_powered = [0] * len(board.emergency_facilities)
        turn = 0
        total_score = 0
        actions: list[Action] = []

        while turn < board.turn_limit:
            remaining_turns = board.turn_limit - turn
            turn_deadline = None
            if self.time_budget_sec is not None:
                elapsed = perf_counter() - started
                remaining_budget = max(
                    _MIN_REMAINING_BUDGET_SEC, self.time_budget_sec - elapsed
                )
                turn_deadline = perf_counter() + remaining_budget / remaining_turns

            power_stamp, boundary_cells = board.compute_powered(wire_masks)
            candidates = board.candidate_actions(
                wire_masks, power_stamp, boundary_cells
            )

            # 候補ごとに1手進めた状態を作り、後続の試行に備える。
            next_states: list[_CandidateState] = []
            for action in candidates:
                next_wire_masks = list(wire_masks)
                next_battery_charge = list(battery_charge)
                next_emergency_ever_powered = list(emergency_ever_powered)
                next_turn, next_total_score, next_power_stamp, next_boundary_cells = (
                    board.apply_action(
                        next_wire_masks,
                        next_battery_charge,
                        next_emergency_ever_powered,
                        turn,
                        total_score,
                        action,
                    )
                )
                next_states.append(
                    (
                        action,
                        next_wire_masks,
                        next_battery_charge,
                        next_emergency_ever_powered,
                        next_turn,
                        next_total_score,
                        next_power_stamp,
                        next_boundary_cells,
                    )
                )

            # 終局まで長い序盤は、各候補に試行を配分できるよう候補数を抑える。
            candidate_limit = (
                self.early_candidate_limit
                if remaining_turns > _EARLY_GAME_REMAINING_TURNS
                else self.late_candidate_limit
            )
            if len(next_states) > candidate_limit:
                next_states.sort(key=lambda item: (item[5], len(item[7])), reverse=True)
                next_states = next_states[:candidate_limit]

            candidate_count = len(next_states)
            # 各候補に対する試行回数と、終局時の累積得点の合計。
            simulation_counts = [0] * candidate_count
            simulation_totals = [0.0] * candidate_count
            total_simulations = 0

            # 各候補を1回ずつ試し、時間不足の場合も先頭の候補は必ず評価する。
            for candidate_index in range(candidate_count):
                if (
                    candidate_index > 0
                    and turn_deadline is not None
                    and perf_counter() >= turn_deadline
                ):
                    break
                value = self._simulate_to_end(board, next_states[candidate_index])
                simulation_counts[candidate_index] += 1
                simulation_totals[candidate_index] += value
                total_simulations += 1

            scale = max(_UCB_MIN_SCORE_SCALE, float(total_score + _UCB_SCORE_OFFSET))
            # 残りの試行は平均得点が高い候補と、試行が少ない候補に配分する。
            simulation_limit = candidate_count * self.simulations_per_candidate
            while total_simulations < simulation_limit and (
                turn_deadline is None or perf_counter() < turn_deadline
            ):
                log_total_simulations = log(total_simulations)
                best_candidate_index = 0
                best_ucb_value = float("-inf")
                for candidate_index in range(candidate_count):
                    if simulation_counts[candidate_index] == 0:
                        best_candidate_index = candidate_index
                        break
                    mean_score = (
                        simulation_totals[candidate_index]
                        / simulation_counts[candidate_index]
                    )
                    ucb = mean_score + _UCB_EXPLORATION_WEIGHT * scale * sqrt(
                        log_total_simulations / simulation_counts[candidate_index]
                    )
                    if ucb > best_ucb_value:
                        best_ucb_value = ucb
                        best_candidate_index = candidate_index
                value = self._simulate_to_end(board, next_states[best_candidate_index])
                simulation_counts[best_candidate_index] += 1
                simulation_totals[best_candidate_index] += value
                total_simulations += 1

            # 試行の平均得点が最高の候補を選ぶ。同値なら1手適用直後の得点で比較する。
            chosen_candidate_index = max(
                (i for i in range(candidate_count) if simulation_counts[i] > 0),
                key=lambda i: (
                    simulation_totals[i] / simulation_counts[i],
                    next_states[i][5],
                ),
                default=0,
            )
            chosen_action = next_states[chosen_candidate_index][0]
            turn, total_score, _, _ = board.apply_action(
                wire_masks,
                battery_charge,
                emergency_ever_powered,
                turn,
                total_score,
                chosen_action,
            )

            if chosen_action is None:
                actions.append(Wait())
            else:
                cell_index, orientation = chosen_action
                actions.append(
                    Rotate(
                        cell_index % board.width, cell_index // board.width, orientation
                    )
                )

        return actions

    def _simulate_to_end(
        self, board: _RolloutBoard, candidate: _CandidateState
    ) -> float:
        """候補手適用後から終局までプレイアウトして最終得点を返す。"""

        (
            _,
            initial_wire_masks,
            initial_battery_charge,
            initial_emergency_ever_powered,
            turn,
            total_score,
            power_stamp,
            boundary_cells,
        ) = candidate
        # 同じ候補を複数回評価できるよう、変更される状態配列をコピーする。
        wire_masks = list(initial_wire_masks)
        battery_charge = list(initial_battery_charge)
        emergency_ever_powered = list(initial_emergency_ever_powered)

        while turn < board.turn_limit:
            action = board.choose_rollout_action(
                self.rng,
                wire_masks,
                battery_charge,
                emergency_ever_powered,
                turn,
                power_stamp,
                boundary_cells,
            )
            turn, total_score, power_stamp, boundary_cells = board.apply_action(
                wire_masks,
                battery_charge,
                emergency_ever_powered,
                turn,
                total_score,
                action,
            )

        return float(total_score)
