"""公式状態から GUI の表示に必要な盤面情報を求める。"""

from collections import deque
from dataclasses import dataclass
from enum import IntEnum
from functools import lru_cache
from typing import Final

from game_solver.game import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    BatteryFacility,
    EmergencyFacility,
    Facility,
    GameEngine,
    PowerPlant,
    Problem,
    Rotate,
    State,
)
from game_solver.game.wire import WireMask, wire_orientations

DIRECTIONS: Final = (
    (0, -1, UP, DOWN),
    (1, 0, RIGHT, LEFT),
    (0, 1, DOWN, UP),
    (-1, 0, LEFT, RIGHT),
)

_LRU_CACHE_SIZE: Final = 16

type Board[T] = tuple[tuple[T, ...], ...]

type PowerDiff = Board[PowerChange]
type PowerDistances = Board[int]
type PowerInflows = Board[WireMask]
type FacilityAwards = Board[FacilityAward | None]


class PowerChange(IntEnum):
    """外部通電の変化。上位ビットは適用後、下位ビットは適用前。"""

    OFF = 0b00
    LOST = 0b01
    GAINED = 0b10
    KEPT = 0b11

    def is_powered(self) -> bool:
        """適用後に外部通電されているか。"""

        return bool(self.value & 0b10)

    def was_powered(self) -> bool:
        """適用前に外部通電されていたか。"""

        return bool(self.value & 0b01)


@dataclass(frozen=True)
class FacilityAward:
    """施設の加点と、確定後に外部から給電される方向を表す。

    inflow_mask は施設から見た接続方向を配線と同じビット配置で表す。
    蓄電だけで加点した場合は 0。
    """

    points: int
    bonus: int = 0
    battery: bool = False
    inflow_mask: WireMask = 0

    @property
    def total(self) -> int:
        """基本点とボーナスを合計した加点を返す。"""

        return self.points + self.bonus


class BoardAnalysis:
    """同じ問題の公式状態から、操作候補と表示用の盤面情報を求める。"""

    def __init__(self, engine: GameEngine) -> None:
        """指定した公式エンジンと通電判定キャッシュを共有する。"""

        self._problem = engine.problem
        self._engine = engine
        self.power_diff = lru_cache(maxsize=_LRU_CACHE_SIZE)(self.power_diff)

    @property
    def problem(self) -> Problem:
        """表示用の解析が対象とする固定の問題を返す。"""

        return self._problem

    def wire_mask(self, state: State, x: int, y: int) -> WireMask:
        """指定マスの現在の配線マスクを返す。配線以外や盤外は 0。"""

        if not (0 <= x < self._problem.width and 0 <= y < self._problem.height):
            return 0

        return state.wire_masks[y * self._problem.width + x]

    def rotation_actions(self, state: State, x: int, y: int) -> tuple[Rotate, ...]:
        """指定マスの合法な回転手を現在の次の向きから時計回りに返す。"""

        if self._engine.is_terminal(state):
            return ()

        wire_mask = self.wire_mask(state, x, y)

        choices = wire_orientations(wire_mask)
        if not choices:
            return ()

        start_index = choices.index(wire_mask)
        sorted_choices = choices[start_index:] + choices[:start_index]

        return tuple(Rotate(x, y, mask) for mask in sorted_choices[1:])

    def rotatable_positions(self, state: State) -> tuple[tuple[int, int], ...]:
        """現在の合法な回転手が存在するマスを行優先順に返す。"""

        positions = {
            (action.y, action.x)
            for action in self._engine.legal_actions(state)
            if isinstance(action, Rotate)
        }
        return tuple((x, y) for y, x in sorted(positions))

    def next_rotatable_position(
        self, state: State, origin: tuple[int, int], dx: int, dy: int
    ) -> tuple[int, int]:
        """指定方向の次の回転可能マスを求め、候補がなければ元の位置を返す。"""

        ox, oy = origin
        candidates: list[tuple[bool, int, int, int, int]] = []

        for x, y in self.rotatable_positions(state):
            # 移動方向への距離と、その方向に直交するずれを求める
            forward = (x - ox) * dx + (y - oy) * dy
            lateral = abs((x - ox) * dy - (y - oy) * dx)
            if forward <= 0:
                continue

            # 直線上の候補を優先し、なければマンハッタン距離・横方向のずれ・行優先順で選ぶ
            candidates.append((lateral != 0, forward + lateral, lateral, y, x))

        if not candidates:
            return origin

        _, _, _, y, x = min(candidates)
        return x, y

    def power_diff(self, before: State, after: State) -> PowerDiff:
        """外部通電の変化を行優先の二次元配列で返す。"""

        before_powered_cells = self._engine.powered_cells(before)
        after_powered_cells = self._engine.powered_cells(after)

        return tuple(
            tuple(
                PowerChange(
                    (int((x, y) in after_powered_cells) << 1)
                    | int((x, y) in before_powered_cells)
                )
                for x in range(self._problem.width)
            )
            for y in range(self._problem.height)
        )

    def power_propagation(
        self, before: State, after: State
    ) -> tuple[PowerDistances, PowerInflows]:
        """確定後の接続に沿って継続通電マスから新規通電マスを探索する。

        継続通電マスの距離は 0、対象外の距離は -1 とする。
        新規通電マスには最短距離と、その距離で到達する全流入方向を記録する。
        """

        problem = self._problem
        width, height = problem.width, problem.height
        masks = after.wire_masks
        diff = self.power_diff(before, after)

        distances = [
            [0 if change == PowerChange.KEPT else -1 for change in row] for row in diff
        ]
        inflows = [[0] * width for _ in range(height)]

        pending = deque(
            (x, y)
            for y, row in enumerate(distances)
            for x, distance in enumerate(row)
            if distance == 0
        )

        while pending:
            x, y = pending.popleft()
            depth = distances[y][x] + 1

            source_mask = masks[y * width + x]
            source_is_wire = source_mask != 0  # False の場合は発電所か施設となる

            # 施設は送電経路の終点とする
            if not source_is_wire and not isinstance(problem.board[y][x], PowerPlant):
                continue

            for dx, dy, outlet, inlet in DIRECTIONS:
                nx, ny = x + dx, y + dy

                # 盤外への伝搬は不可
                if not (0 <= nx < width and 0 <= ny < height):
                    continue

                # 新規通電マスのみを探索する
                if diff[ny][nx] != PowerChange.GAINED:
                    continue

                # 送電元が配線なら送電先への接続口が必要
                if source_is_wire and not (source_mask & outlet):
                    continue

                target_mask = masks[ny * width + nx]
                target_is_wire = target_mask != 0

                if target_is_wire:
                    # 送電先が配線なら、送電元への接続口が必要
                    if not (target_mask & inlet):
                        continue
                elif not source_is_wire:
                    # 発電所から施設への直接給電は不可
                    continue

                # 初回到達時に最短距離を確定する
                if distances[ny][nx] == -1:
                    distances[ny][nx] = depth
                    pending.append((nx, ny))

                # 最短距離で到達するすべての流入方向を記録する
                if distances[ny][nx] == depth:
                    inflows[ny][nx] |= inlet

        return (
            tuple(tuple(row) for row in distances),
            tuple(tuple(row) for row in inflows),
        )

    def awards(self, before: State, after: State) -> FacilityAwards:
        """確定済みの一手から施設別の表示を組み立てる。"""

        problem = self._problem
        powered = self._engine.powered_cells(after)
        awards: list[list[FacilityAward | None]] = [
            [None] * problem.width for _ in range(problem.height)
        ]

        ever_not_supply_emergency = {
            (x, y)
            for slot, (x, y) in enumerate(problem.emergency_positions)
            if not before.emergency_ever_powered[slot]
        }

        # 通電しているマスを走査して施設の加点情報と流入方向を記録する
        for x, y in powered:
            bonus = 0
            match problem.board[y][x]:
                case Facility(points=points) | BatteryFacility(points=points):
                    pass
                case EmergencyFacility(points=points, bonus=reward, deadline=deadline):
                    if (x, y) in ever_not_supply_emergency and after.turn <= deadline:
                        bonus = reward
                case _:
                    continue

            inflow_mask: WireMask = 0
            for dx, dy, direction, neighbor_port in DIRECTIONS:
                nx, ny = x + dx, y + dy
                if (nx, ny) in powered and self.wire_mask(
                    after, nx, ny
                ) & neighbor_port:
                    inflow_mask |= direction

            awards[y][x] = FacilityAward(points, bonus=bonus, inflow_mask=inflow_mask)

        # 通電していなくても得点が加算される場合がある蓄電施設を別途追加
        battery_powered = (
            (x, y)
            for slot, (x, y) in enumerate(problem.battery_positions)
            if (x, y) not in powered
            and after.battery_charge[slot] < before.battery_charge[slot]
        )

        for x, y in battery_powered:
            cell = problem.board[y][x]
            assert isinstance(cell, BatteryFacility)
            awards[y][x] = FacilityAward(cell.points, battery=True)

        return tuple(tuple(row) for row in awards)
