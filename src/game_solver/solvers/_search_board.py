"""高速探索用の盤面表現。公式エンジンと同じセル配置・施設情報を保持する。"""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from typing import Final

from game_solver.game import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    BatteryFacility,
    EmergencyFacility,
    Facility,
    PowerPlant,
    Problem,
    Wire,
)
from game_solver.game.wire import WireMask, wire_orientations

# (dx, dy, 現在のセルから出るポート, 隣接セルに入るポート)
DIRECTIONS: Final = (
    (0, -1, UP, DOWN),
    (1, 0, RIGHT, LEFT),
    (0, 1, DOWN, UP),
    (-1, 0, LEFT, RIGHT),
)


# セル番号で参照する配列に格納する施設種別
NO_FACILITY: Final = 0
NORMAL_FACILITY: Final = 1
BATTERY_FACILITY: Final = 2
EMERGENCY_FACILITY: Final = 3
NO_FACILITY_SLOT: Final = -1
UNREACHABLE_DISTANCE: Final = 999

# 探索内部の操作は (セル番号, 回転後の配線マスク)。None は待機。
type SearchAction = tuple[int, WireMask] | None


class SearchBoard:
    """ビーム探索とロールアウトが共用する盤面の静的情報と通電探索用の作業領域。

    セル番号は y * width + x。配線マスクや隣接情報はこの番号で参照する。
    蓄電残量と緊急施設の初回通電記録は Problem の施設位置順で管理する。
    向き・残量・累積得点などの探索状態は各ソルバーが保持する。
    """

    def __init__(self, problem: Problem) -> None:
        self.width = problem.width
        self.height = problem.height
        self.cell_count = self.width * self.height
        self.turn_limit = problem.turn_limit

        self.is_power_plant = [False] * self.cell_count
        self.is_wire = [False] * self.cell_count
        self.initial_wire_masks = [0] * self.cell_count
        self.orientations: list[tuple[WireMask, ...]] = [
            () for _ in range(self.cell_count)
        ]
        self.rotatable_wires: list[int] = []

        # 単一セルの情報を高速に取得するための平坦化配列。
        self.facility_kinds = [NO_FACILITY] * self.cell_count
        self.facility_points = [0] * self.cell_count
        self.facility_slots = [NO_FACILITY_SLOT] * self.cell_count

        # 配線・発電所・施設の情報はセル番号で参照する。
        self.power_plants: list[int] = []
        # (セル番号, 基本点)
        self.normal_facilities: list[tuple[int, int]] = []
        # (セル番号, 基本点, 蓄電容量)。リスト上の添字は蓄電残量の添字と同じ。
        self.battery_facilities: list[tuple[int, int, int]] = []
        # (セル番号, 基本点, 期限, ボーナス)。初回通電記録と同じ順序。
        self.emergency_facilities: list[tuple[int, int, int, int]] = []
        # (セル番号, 施設種別, 基本点, 蓄電・緊急施設別の添字)
        self.all_facilities: list[tuple[int, int, int, int]] = []
        # (隣接セル番号, 現在のセルから出るポート, 隣接セルに入るポート)
        self.neighbors: list[tuple[tuple[int, int, int], ...]] = [
            () for _ in range(self.cell_count)
        ]

        battery_slots = {
            position: slot for slot, position in enumerate(problem.battery_positions)
        }
        emergency_slots = {
            position: slot for slot, position in enumerate(problem.emergency_positions)
        }

        # 盤面を一度走査してセル種別と配線の向きの候補を記録する。
        for y, row in enumerate(problem.board):
            for x, cell in enumerate(row):
                cell_index = y * self.width + x

                match cell:
                    case PowerPlant():
                        self.is_power_plant[cell_index] = True
                        self.power_plants.append(cell_index)

                    case Wire(initial_mask=initial_mask):
                        self.is_wire[cell_index] = True
                        self.initial_wire_masks[cell_index] = initial_mask
                        orientations = wire_orientations(initial_mask)
                        self.orientations[cell_index] = orientations
                        if len(orientations) > 1:
                            self.rotatable_wires.append(cell_index)

                    case Facility(points=points):
                        self.facility_kinds[cell_index] = NORMAL_FACILITY
                        self.facility_points[cell_index] = points
                        self.normal_facilities.append((cell_index, points))
                        self.all_facilities.append(
                            (cell_index, NORMAL_FACILITY, points, NO_FACILITY_SLOT)
                        )

                    case BatteryFacility(points=points):
                        slot = battery_slots[(x, y)]
                        self.facility_kinds[cell_index] = BATTERY_FACILITY
                        self.facility_points[cell_index] = points
                        self.facility_slots[cell_index] = slot
                        self.all_facilities.append(
                            (cell_index, BATTERY_FACILITY, points, slot)
                        )

                    case EmergencyFacility(points=points):
                        slot = emergency_slots[(x, y)]
                        self.facility_kinds[cell_index] = EMERGENCY_FACILITY
                        self.facility_points[cell_index] = points
                        self.facility_slots[cell_index] = slot
                        self.all_facilities.append(
                            (cell_index, EMERGENCY_FACILITY, points, slot)
                        )

        # 公式 State と同じ順序で蓄電施設・緊急施設の情報を格納する。
        for x, y in problem.battery_positions:
            battery = problem.board[y][x]
            assert isinstance(battery, BatteryFacility)
            self.battery_facilities.append(
                (y * self.width + x, battery.points, battery.capacity)
            )

        for x, y in problem.emergency_positions:
            emergency = problem.board[y][x]
            assert isinstance(emergency, EmergencyFacility)
            self.emergency_facilities.append(
                (
                    y * self.width + x,
                    emergency.points,
                    emergency.deadline,
                    emergency.bonus,
                )
            )

        # 空きマスを除いた隣接関係を前計算する。通電の可否は配線マスクで判断する。
        for y in range(self.height):
            for x in range(self.width):
                cell_index = y * self.width + x
                if problem.board[y][x] is None:
                    continue

                adjacent_cells: list[tuple[int, int, int]] = []
                for dx, dy, outlet, inlet in DIRECTIONS:
                    nx, ny = x + dx, y + dy
                    if (
                        0 <= nx < self.width
                        and 0 <= ny < self.height
                        and problem.board[ny][nx] is not None
                    ):
                        adjacent_cells.append((ny * self.width + nx, outlet, inlet))
                self.neighbors[cell_index] = tuple(adjacent_cells)

        # facility_distances[施設一覧の添字][セル番号] は距離表の値。
        self.facility_distances: list[list[int]] = [
            self._distances_from_facility(cell_index)
            for cell_index, _, _, _ in self.all_facilities
        ]
        # powered_stamps[cell_index] == power_stamp なら、その探索で通電している。
        self.powered_stamps = [0] * self.cell_count
        self._power_stamp = 0

    def _distances_from_facility(self, target_index: int) -> list[int]:
        """対象施設から配線だけを辿った最短距離を求める。

        配線の向きは考慮しない。各施設の距離表は、その施設への接近度を
        評価するために使う。
        """

        distances = [UNREACHABLE_DISTANCE] * self.cell_count
        distances[target_index] = 0
        queue: deque[int] = deque([target_index])
        while queue:
            current_index = queue.popleft()
            next_distance = distances[current_index] + 1
            for neighbor_index, _, _ in self.neighbors[current_index]:
                if (
                    self.is_wire[neighbor_index]
                    and distances[neighbor_index] > next_distance
                ):
                    distances[neighbor_index] = next_distance
                    queue.append(neighbor_index)
        return distances

    def compute_powered(self, wire_masks: Sequence[int]) -> tuple[int, list[int]]:
        """発電所から通電を伝搬し、(通電スタンプ, 境界セル一覧) を返す。

        セル番号ごとのスタンプを更新することで、探索のたびに通電フラグを
        全件初期化する必要をなくす。境界セルは未通電の隣接セルがある
        通電セルを指す。次の通電探索を行うと、一部のセルのスタンプが上書きされる。
        """

        self._power_stamp += 1
        power_stamp = self._power_stamp
        powered_stamps = self.powered_stamps
        neighbors = self.neighbors

        stack = list(self.power_plants)
        for cell_index in stack:
            powered_stamps[cell_index] = power_stamp

        boundary_cells: list[int] = []
        while stack:
            current_index = stack.pop()
            current_mask = wire_masks[current_index]
            current_is_wire = current_mask != 0
            has_unpowered_neighbor = False
            for neighbor_index, outlet, inlet in neighbors[current_index]:
                if powered_stamps[neighbor_index] == power_stamp:
                    continue
                has_unpowered_neighbor = True
                if current_is_wire and not (current_mask & outlet):
                    continue
                neighbor_mask = wire_masks[neighbor_index]
                if neighbor_mask != 0:
                    if not (neighbor_mask & inlet):
                        continue
                    stack.append(neighbor_index)
                elif not current_is_wire:
                    continue
                powered_stamps[neighbor_index] = power_stamp
            if has_unpowered_neighbor:
                boundary_cells.append(current_index)
        return power_stamp, boundary_cells
