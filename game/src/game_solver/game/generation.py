"""seed から初期盤面を組み立てる。"""

from __future__ import annotations

from random import Random

from .problem import (
    BatteryFacility,
    Cell,
    EmergencyFacility,
    Facility,
    PowerPlant,
    Problem,
    Wire,
)
from .wire import DOWN, LEFT, RIGHT, UP, WireMask, wire_orientations

# NOTE: 生成アルゴリズムはソルバと並行して作成していく（難易度の調整のため）ため、現在は暫定実装となる
# TODO: 生成アルゴリズムの設計・実装


def generate_simple_problem(
    seed: int, width: int, height: int, turn_limit: int
) -> Problem:
    """水平の幹線と、その上下の施設を持つ開発用盤面を生成する。"""

    if width < 3 or height < 3:
        raise ValueError("Simple boards require width and height of at least 3")

    rng = Random(seed)
    board: list[list[Cell]] = [[None] * width for _ in range(height)]

    y = height // 2
    board[y][0] = PowerPlant()
    for x in range(1, width - 1):
        board[y][x] = _scrambled_wire(rng, LEFT | RIGHT | UP)
        board[y - 1][x] = BatteryFacility(4, 2) if x == 1 else Facility(2)
        board[y + 1][x] = (
            EmergencyFacility(3, deadline=max(1, turn_limit // 2), bonus=6)
            if x == 1
            else Facility(3)
        )

    return Problem(tuple(tuple(row) for row in board), turn_limit)


def generate_competition_problem(
    seed: int, width: int, height: int, turn_limit: int
) -> Problem:
    """共用幹線と、送電先が競合する二つの地区を持つ公式候補盤面を生成する。

    各地区には1基ずつ蓄電施設と緊急施設があり、同じL字配線を取り合う。
    どの施設にも個別に復旧経路があり、規定ターン内にその向きへ変更できる。
    """

    if width < 7 or height < 5:
        raise ValueError("Competition boards require width >= 7 and height >= 5")
    if turn_limit < width:
        raise ValueError("Competition boards require at least width turns")

    rng = Random(seed)
    board: list[list[Cell]] = [[None] * width for _ in range(height)]
    trunk_y = rng.randrange(2, height - 2)
    columns = range(1, width - 1)
    north_x, south_x = rng.sample(columns, 2)
    district_columns = {north_x, south_x}
    normal_slots = [
        (x, dy) for x in columns if x not in district_columns for dy in (-1, 1)
    ]
    normal_count = rng.randint(6, min(8, len(normal_slots)))
    normal_sites = rng.sample(normal_slots, normal_count)
    # 通常施設の基本点の総量をそろえつつ、配分と施設数を変える。
    normal_points = [2] * normal_count
    for slot in rng.sample(range(normal_count), 16 - 2 * normal_count):
        normal_points[slot] += 1

    board[trunk_y][0] = PowerPlant()
    trunk_branches = {north_x: UP, south_x: DOWN}
    for (x, dy), points in zip(normal_sites, normal_points, strict=True):
        board[trunk_y + dy][x] = Facility(points)
        trunk_branches.setdefault(x, UP if dy < 0 else DOWN)

    scrambled_columns = set(rng.sample(columns, len(columns) // 2))
    for x in columns:
        horizontal = LEFT | RIGHT
        branch = trunk_branches.get(x, 0)
        target = horizontal | branch
        orientations = wire_orientations(target)
        candidates = [
            mask
            for mask in orientations
            if ((mask & horizontal) != horizontal) == (x in scrambled_columns)
        ]
        board[trunk_y][x] = Wire(rng.choice(candidates))

    for x, dy in ((north_x, -1), (south_x, 1)):
        board[trunk_y + dy][x] = _scrambled_wire(rng, UP | DOWN)
        selector_y = trunk_y + 2 * dy
        board[selector_y][x] = _scrambled_wire(rng, UP | RIGHT)
        side = rng.choice((-1, 1))
        board[selector_y][x + side] = BatteryFacility(rng.randint(3, 4), 2)
        board[selector_y][x - side] = EmergencyFacility(
            rng.randint(3, 4),
            deadline=min(turn_limit, x + 2 + rng.randint(2, 4)),
            bonus=6,
        )

    if rng.choice((False, True)):
        # 向きを反転した配線を含め、盤面全体を左右反転する。
        board = [[_mirror_cell(cell) for cell in reversed(row)] for row in board]

    return Problem(tuple(tuple(row) for row in board), turn_limit)


def _scrambled_wire(rng: Random, shape: WireMask) -> Wire:
    """指定した形状の配線をランダムな向きで置く。"""

    return Wire(rng.choice(wire_orientations(shape)))


def _mirror_cell(cell: Cell) -> Cell:
    """左右反転に合わせて配線の左と右の接続口を入れ替える。"""

    if isinstance(cell, Wire):
        mask = cell.initial_mask

        return Wire(
            (mask & (UP | DOWN))
            | (RIGHT if mask & LEFT else 0)
            | (LEFT if mask & RIGHT else 0)
        )

    return cell
