"""問題生成と、採点と参加者の探索に共通の公式ルールを提供する。"""

from __future__ import annotations

from functools import lru_cache
from random import Random
from typing import Final

from .action import Action, Rotate, Wait
from .problem import (
    BatteryFacility,
    Cell,
    EmergencyFacility,
    Facility,
    PowerPlant,
    Problem,
    Wire,
)
from .state import State
from .wire import DOWN, LEFT, RIGHT, UP, same_wire_shape, wire_orientations

# (dx, dy, outlet, inlet)
# dx: 隣接マスの相対位置の x 成分
# yx: 隣接マスの相対位置の y 成分
# outlet: 現在のマスから見た接続方向
# inlet: 隣接マスから見た接続方向
_DIRECTIONS = (
    (0, -1, UP, DOWN),
    (1, 0, RIGHT, LEFT),
    (0, 1, DOWN, UP),
    (-1, 0, LEFT, RIGHT),
)

_LRU_CACHE_SIZE: Final = 1024


class GameEngine:
    """問題生成、状態遷移、得点計算を定義する公式エンジン。

    進行中の状態は呼び出し側が保持する。参加者は直接利用でき、
    独自エンジンの遷移と得点を検証する際にも参照できる。
    状態を取るメソッドには、同じ問題の初期化・状態遷移で得た状態を渡す。
    """

    @staticmethod
    def create_problem(seed: int) -> Problem:
        """暫定の7*7盤面で、配線の向きと施設の基本点を seed から決める。"""

        # TODO: 生成アルゴリズムを実装して暫定実装と置き換える
        rng = Random(seed)
        board: list[list[Cell]] = [[None] * 7 for _ in range(7)]
        board[3][0] = PowerPlant()

        for x in range(1, 6):
            board[3][x] = Wire(rng.choice(wire_orientations(UP | RIGHT | LEFT)))
            for y in (2, 4):
                points = rng.randint(2, 5)
                if x == 1:
                    board[y][x] = BatteryFacility(points)
                elif x == 3:
                    board[y][x] = EmergencyFacility(points, deadline=6, bonus=6)
                else:
                    board[y][x] = Facility(points)

        return Problem(tuple(tuple(row) for row in board), turn_limit=12)

    def __init__(self, problem: Problem) -> None:
        """状態間で共有する固定の問題情報を受け取る。"""

        # 問題インスタンス
        self.problem = problem

        # 1次元化した盤面
        self._cells = tuple(cell for row in problem.board for cell in row)

        # 発電所のインデックス
        self._plants = tuple(
            index
            for index, cell in enumerate(self._cells)
            if isinstance(cell, PowerPlant)
        )

        # 初期配線マスク（配線のないマスは 0）
        self._initial_masks = bytes(
            cell.initial_mask if isinstance(cell, Wire) else 0 for cell in self._cells
        )

        # 各マスの隣接マス
        self._neighbors = tuple(
            self._adjacent(index) for index in range(len(self._cells))
        )

        # 回転操作の全候補
        self._rotations = tuple(
            Rotate(index % problem.width, index // problem.width, mask)
            for index, initial in enumerate(self._initial_masks)
            for orientations in (wire_orientations(initial),)
            if len(orientations) > 1
            for mask in orientations
        )

        # 問題ごとに通電結果をキャッシュする
        self._powered_indices = lru_cache(maxsize=_LRU_CACHE_SIZE)(
            self._powered_indices
        )

    def initial_state(self) -> State:
        """得点処理を行う前の初期状態を返す。"""

        return State(
            self._initial_masks,
            bytes(len(self.problem.battery_positions)),  # 指定バイト 0x00 で埋める
            bytes(len(self.problem.emergency_positions)),
            turn=0,
            total_score=0,
        )

    def legal_actions(self, state: State) -> tuple[Action, ...]:
        """合法手を列挙する。終了状態では空のタプルを返す。"""

        if self.is_terminal(state):
            return ()

        width = self.problem.width
        return (
            Wait(),
            *(
                action
                for action in self._rotations
                if state.wire_masks[action.y * width + action.x] != action.orientation
            ),
        )

    def is_legal_action(self, state: State, action: Action) -> bool:
        """指定された手が合法か判定する。終了状態では常に偽を返す。"""

        # 競技参加者の入力の検証境界とし、厳密な型チェックも行う

        if self.is_terminal(state):
            return False

        if isinstance(action, Wait):
            return True

        if isinstance(action, Rotate):
            x, y, target = action.x, action.y, action.orientation
            if (
                type(x) is not int
                or type(y) is not int
                or type(target) is not int
                or not 0 <= x < self.problem.width
                or not 0 <= y < self.problem.height
            ):
                return False

            current = state.wire_masks[y * self.problem.width + x]
            return same_wire_shape(current, target) and target != current

        return False

    def apply_action(self, state: State, action: Action) -> State:
        """一手を適用し、得点処理後の新しい状態を返す。

        入力の状態と操作は変更しない。

        Raises:
            ValueError: 操作が合法でない場合。
        """

        if not self.is_legal_action(state, action):
            raise ValueError("Illegal action")

        # 配線状態の更新
        if isinstance(action, Wait):
            masks = state.wire_masks
        else:
            index = action.y * self.problem.width + action.x
            updated_masks = bytearray(state.wire_masks)
            updated_masks[index] = action.orientation
            masks = bytes(updated_masks)

        # 通電状態などの更新
        powered = self._powered_indices(masks)
        charge = bytearray(state.battery_charge)
        ever_powered = bytearray(state.emergency_ever_powered)
        turn = state.turn + 1

        # 最初に通常施設の合計スコアを計算
        points = sum(
            cell.points
            for index in powered
            if isinstance(cell := self._cells[index], Facility)
        )

        # 蓄電施設の状態更新・スコア加算処理
        for slot, (x, y) in enumerate(self.problem.battery_positions):
            cell = self.problem.board[y][x]
            assert isinstance(cell, BatteryFacility)

            if y * self.problem.width + x in powered:
                charge[slot] = cell.capacity
                points += cell.points
            elif charge[slot]:
                charge[slot] -= 1
                points += cell.points

        # 緊急施設の状態更新・スコア加算処理
        for slot, (x, y) in enumerate(self.problem.emergency_positions):
            cell = self.problem.board[y][x]
            assert isinstance(cell, EmergencyFacility)

            if y * self.problem.width + x in powered:
                points += cell.points
                if not ever_powered[slot] and turn <= cell.deadline:
                    points += cell.bonus
                ever_powered[slot] = 1

        return State(
            masks,
            state.battery_charge if charge == state.battery_charge else bytes(charge),
            state.emergency_ever_powered
            if ever_powered == state.emergency_ever_powered
            else bytes(ever_powered),
            turn,
            state.total_score + points,
        )

    def is_terminal(self, state: State) -> bool:
        """規定ターンを消化したか判定する。"""

        return state.turn >= self.problem.turn_limit

    def score(self, state: State) -> int:
        """状態に記録された現在の累積得点を返す。"""

        return state.total_score

    def powered_cells(self, state: State) -> frozenset[tuple[int, int]]:
        """すべての発電所と、そこから通電する配線・施設の座標 (x, y) を返す。"""

        width = self.problem.width
        return frozenset(
            (index % width, index // width)
            for index in self._powered_indices(state.wire_masks)
        )

    def _adjacent(self, index: int) -> tuple[tuple[int, int, int], ...]:
        """盤内の隣接先と、両マスで向かい合う接続口を返す。"""

        width, height = self.problem.width, self.problem.height
        x, y = index % width, index // width

        # neighbor: 隣接マスのインデックス
        # outlet: 現在のマスから見た接続方向
        # inlet: 隣接マスから見た接続方向
        return tuple(
            (ny * width + nx, outlet, inlet)
            for dx, dy, outlet, inlet in _DIRECTIONS
            if 0 <= (nx := x + dx) < width
            and 0 <= (ny := y + dy) < height
            and self._cells[ny * width + nx] is not None
        )

    def _powered_indices(self, masks: bytes) -> frozenset[int]:
        """すべての発電所から配線をたどり、施設を終点として到達マスを集める。"""

        powered = set(self._plants)
        pending = list(self._plants)

        while pending:
            index = pending.pop()  # 現在マスは発電所か配線マス
            current_mask = masks[index]
            current_is_wire = current_mask != 0

            for neighbor, outlet, inlet in self._neighbors[index]:
                # 隣接マスが既に通電している場合はスキップ
                if neighbor in powered:
                    continue

                # 現在マスが配線で隣接マスに接続していない場合はスキップ
                if current_is_wire and not (current_mask & outlet):
                    continue

                # 隣接マスは施設か配線マス
                neighbor_mask = masks[neighbor]
                neighbor_is_wire = neighbor_mask != 0
                if neighbor_is_wire:
                    # 隣接マスが配線で現在マスに接続していない場合はスキップ
                    if not (masks[neighbor] & inlet):
                        continue

                    pending.append(neighbor)

                elif not current_is_wire:
                    # 発電所から施設への直接給電は不可
                    continue

                # 隣接マスを通電済みに追加
                powered.add(neighbor)

        return frozenset(powered)
