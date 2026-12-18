"""seed から初期盤面を組み立てる。

競技用盤面は次の順に生成する。
1. ポケット（給電先の切り替えが必要な施設区画）と発電所の位置を決める。
2. それらを結ぶ幹線と迂回路を作り、支線と施設を追加する。
3. 接続関係を配線形状に変換して初期の向きを崩し、復旧コストを検査する。

座標集合と接続辺は生成途中のレイアウトを表す。実際のセルは配置が
決まってから構築する。各試行は同じ乱数生成器を使い、失敗時は次の試行へ進む。
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from itertools import pairwise
from random import Random
from types import NoneType
from typing import Final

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

type Coord = tuple[int, int]
# 隣接する2座標の無向辺。座標の順序に関係なく同じ接続を表す。
type _Edge = frozenset[Coord]

# (dx, dy, 現在のセルから出るポート, 隣接セルに入るポート)
_DIRECTIONS: Final = (
    (0, -1, UP, DOWN),
    (1, 0, RIGHT, LEFT),
    (0, 1, DOWN, UP),
    (-1, 0, LEFT, RIGHT),
)


# 盤面のサイズと配置の試行上限
_SIMPLE_MIN_SIZE: Final = 3
_COMPETITION_MIN_SIZE: Final = 12
_COMPETITION_MIN_TURNS: Final = 20
_LARGE_BOARD_MIN_SIZE: Final = 14
_STANDARD_PLANT_COUNT: Final = 2
_LARGE_PLANT_COUNT: Final = 3
_BOARD_ATTEMPTS: Final = 60
_POCKET_ATTEMPTS: Final = 150
_POCKET_QUADRANT_ATTEMPTS: Final = 110
_POCKET_BORDER_MARGIN: Final = 2
_POCKET_MIN_SEPARATION: Final = 5
_PLANT_ENTRANCE_MIN_DISTANCE: Final = 3
_PLANT_MIN_SEPARATION: Final = 6
_PLANT_FALLBACK_SEPARATIONS: Final = (8, 6, 4)
_PLANT_OUTER_CANDIDATE_DIVISOR: Final = 3
_QUADRANTS: Final = ((0, 0), (1, 0), (0, 1), (1, 1))
_MIN_OCCUPIED_PER_QUADRANT: Final = 8
_QUADRANT_OCCUPANCY_AREA_DIVISOR: Final = 20

# 幹線の迂回路、支線、施設の配置条件
_MAX_LOOPS: Final = 7
_LOOP_GOAL_LOOKAHEAD: Final = 19
_LOOP_ENDPOINT_DISTANCE: Final = (3, 10)
_LOOP_PATH_CELL_COUNT: Final = (4, 14)
_SPUR_COUNT_RANGE: Final = (5, 8)
_SPUR_BASE_MAX_DEGREE: Final = 2
_SPUR_EXTENSION_CHANCE: Final = 0.6
_DENSITY_RADIUS: Final = 2
_MIN_NORMAL_FACILITIES: Final = 8
_NORMAL_FACILITY_TARGET_RANGE: Final = (12, 16)
_NORMAL_FACILITY_POINTS: Final = (2, 4)
_MAX_EXTRA_EMERGENCIES: Final = 2
_EXTRA_EMERGENCY_CHANCE: Final = 0.16
_MAIN_WIRE_SCRAMBLE_CHANCE: Final = 0.68
_EXTRA_WIRE_PORT_CHANCE: Final = 0.2
_ROTATIONS_PER_CYCLE: Final = len(_DIRECTIONS)

# 緊急施設の配点と期限。仮期限は最短復旧手数の検証後に上書きする。
_PROVISIONAL_DEADLINE: Final = 1
_MIN_EMERGENCY_DEADLINE: Final = 4
_EMERGENCY_DEADLINE_SLACK: Final = (2, 6)
_STANDARD_EMERGENCY_POINTS: Final = (3, 4)
_STANDARD_EMERGENCY_BONUS: Final = (6, 9)
_L_SWITCH_EMERGENCY_CHANCE: Final = 0.75
_L_SWITCH_EMERGENCY_BONUS: Final = (6, 10)
_L_SWITCH_NORMAL_POINTS: Final = (4, 6)
_T_MUX_SECOND_BATTERY_CHANCE: Final = 0.5
_T_MUX_BATTERY_POINTS: Final = (3, 4)
_T_MUX_FIRST_BATTERY_CAPACITY: Final = (2, 3)
_T_MUX_SECOND_BATTERY_CAPACITY: Final = (3, 5)
_T_MUX_NORMAL_POINTS: Final = (3, 5)
_DUAL_EMERGENCY_POINTS: Final = (3, 5)
_DUAL_EMERGENCY_BONUS: Final = (7, 10)
_SWITCH_BATTERY_POINTS: Final = (3, 5)
_SWITCH_BATTERY_CAPACITY: Final = (2, 4)

_SIMPLE_UPPER_POINTS: Final = 2
_SIMPLE_LOWER_POINTS: Final = 3
_SIMPLE_BATTERY_POINTS: Final = 4
_SIMPLE_BATTERY_CAPACITY: Final = 2
_SIMPLE_EMERGENCY_BONUS: Final = 6


@dataclass(frozen=True, slots=True)
class _PocketTemplate:
    """切替配線を原点 (0, 0) とするポケット内の相対座標。"""

    switch_mask: WireMask
    entrances: tuple[Coord, ...]
    facilities: tuple[Coord, ...]
    # 周囲の予約空きマスは、幹線から施設への迂回給電を防ぐ。
    reserved_empty: tuple[Coord, ...]


_POCKET_TEMPLATES: dict[str, _PocketTemplate] = {
    # 入口から L 字で 2 施設を切り替える 1-of-2 ボトルネック
    "L_switch": _PocketTemplate(
        switch_mask=UP | RIGHT,
        entrances=((-1, 0),),
        facilities=((0, -1), (0, 1)),
        reserved_empty=((1, 0), (-1, -1), (1, -1), (0, -2), (-1, 1), (1, 1), (0, 2)),
    ),
    # 入口から T 字で 3 施設中 2 施設まで同時通電できる 2-of-3 ボトルネック
    "T_mux": _PocketTemplate(
        switch_mask=UP | RIGHT | DOWN,
        entrances=((-1, 0),),
        facilities=((0, -1), (0, 1), (1, 0)),
        reserved_empty=((-1, -1), (1, -1), (0, -2), (-1, 1), (1, 1), (0, 2), (2, 0)),
    ),
    # 南と西の 2 系統の給電から直線配線で 1 施設を選ぶ両給電ボトルネック
    "Straight_dual": _PocketTemplate(
        switch_mask=UP | DOWN,
        entrances=((0, 1), (-1, 0)),
        facilities=((0, -1), (1, 0)),
        reserved_empty=((-1, -1), (1, -1), (0, -2), (1, 1), (2, 0)),
    ),
}


@dataclass(frozen=True, slots=True)
class _PlacedPocket:
    """テンプレートを回転・平行移動した盤面上のポケット。"""

    kind: str
    switch_position: Coord
    switch_mask: WireMask
    entrances: tuple[Coord, ...]
    facilities: tuple[Coord, ...]
    reserved_empty: tuple[Coord, ...]


def generate_simple_problem(
    seed: int | None, width: int, height: int, turn_limit: int
) -> Problem:
    """水平の幹線と、その上下の施設を持つ開発用盤面を生成する。"""

    if min(width, height) < _SIMPLE_MIN_SIZE:
        raise ValueError("Simple boards require width and height of at least 3")

    rng = Random(seed)
    board: list[list[Cell]] = [[None] * width for _ in range(height)]

    y = height // 2
    board[y][0] = PowerPlant()
    for x in range(1, width - 1):
        board[y][x] = _scrambled_wire(rng, LEFT | RIGHT | UP)
        # 発電所の隣に蓄電施設と緊急施設を置き、残りは通常施設で埋める。
        if x == 1:
            board[y - 1][x] = BatteryFacility(
                _SIMPLE_BATTERY_POINTS, _SIMPLE_BATTERY_CAPACITY
            )
            board[y + 1][x] = EmergencyFacility(
                _SIMPLE_LOWER_POINTS,
                deadline=max(1, turn_limit // 2),
                bonus=_SIMPLE_EMERGENCY_BONUS,
            )
        else:
            board[y - 1][x] = Facility(_SIMPLE_UPPER_POINTS)
            board[y + 1][x] = Facility(_SIMPLE_LOWER_POINTS)

    return Problem(tuple(tuple(row) for row in board), turn_limit)


def generate_competition_problem(
    seed: int | None, width: int, height: int, turn_limit: int
) -> Problem:
    """複数発電所・ループ候補・障害物・複数排他的ボトルネックを持つ盤面を生成する。"""

    if min(width, height) < _COMPETITION_MIN_SIZE:
        raise ValueError("Competition boards require width >= 12 and height >= 12")
    if turn_limit < _COMPETITION_MIN_TURNS:
        raise ValueError("Competition boards require turn_limit >= 20")

    rng = Random(seed)
    for _ in range(_BOARD_ATTEMPTS):
        problem = _try_generate_board(rng, width, height, turn_limit)
        if problem is not None:
            return problem

    raise RuntimeError(f"Failed to generate competition board for seed={seed}")


def _try_generate_board(
    rng: Random, width: int, height: int, turn_limit: int
) -> Problem | None:
    """競技用盤面を1回生成し、配置条件と復旧コストの検査に通れば返す。"""

    # 1. 排他的ボトルネックポケットを複数配置する
    is_large_board = min(width, height) >= _LARGE_BOARD_MIN_SIZE
    pocket_kinds = (
        ["L_switch", "T_mux", "Straight_dual", rng.choice(["L_switch", "T_mux"])]
        if is_large_board
        else ["L_switch", "T_mux", "Straight_dual"]
    )
    rng.shuffle(pocket_kinds)

    pockets = _place_pockets(rng, width, height, pocket_kinds)
    if pockets is None:
        return None

    # 発電所はポケット全体を避ける。幹線は入口だけを使用できる。
    pocket_switches = {p.switch_position for p in pockets}
    pocket_facilities = {pos for p in pockets for pos in p.facilities}
    pocket_entrances = {pos for p in pockets for pos in p.entrances}
    reserved_empty = {pos for p in pockets for pos in p.reserved_empty}
    occupied_by_pockets = pocket_switches | pocket_facilities | pocket_entrances
    blocked_for_main = pocket_switches | pocket_facilities | reserved_empty

    # 2. 複数の発電所を互いに離して配置する
    plant_count = _LARGE_PLANT_COUNT if is_large_board else _STANDARD_PLANT_COUNT
    plants = _place_plants(
        rng,
        width,
        height,
        plant_count,
        occupied_by_pockets | reserved_empty,
        pocket_entrances,
    )
    if plants is None:
        return None

    # 3. 発電所とポケット入口を結ぶ分岐網 + ループ候補を構築する
    plant_set = set(plants)
    main_wires, edges = _build_main_network(
        rng,
        width,
        height,
        plants,
        pockets,
        blocked_for_main | plant_set,
    )
    if not main_wires:
        return None

    # 4. 短い支線を伸ばし、その後に幹線・支線から給電する施設を配置する。
    # ポケット入口は幹線に含まれるが、新しい施設や支線の配置先には使わない。
    forbidden = blocked_for_main | plant_set | pocket_entrances
    _extend_spurs(rng, width, height, main_wires, edges, forbidden)
    normal_facilities, extra_emergencies = _place_main_facilities(
        rng, width, height, main_wires, edges, forbidden
    )
    if len(normal_facilities) < _MIN_NORMAL_FACILITIES:
        return None

    # 盤面全体の4象限すべてがバランスよく使われているか検査する
    occupied = (
        main_wires
        | plant_set
        | pocket_switches
        | pocket_facilities
        | set(normal_facilities)
        | set(extra_emergencies)
    )
    if not _has_balanced_occupancy(occupied, width, height):
        return None

    # 5. 座標と接続辺で表したレイアウトを実際のセルへ変換する。
    board: list[list[Cell]] = [[None] * width for _ in range(height)]
    for px, py in plants:
        board[py][px] = PowerPlant()

    # 緊急施設は仮期限で配置し、登録順を保って後で期限を確定する。
    emergencies: dict[Coord, EmergencyFacility] = {}
    for (x, y), points in normal_facilities.items():
        board[y][x] = Facility(points)

    for pocket in pockets:
        _populate_pocket_facilities(rng, pocket, emergencies, board)

    for pos in extra_emergencies:
        _place_emergency(
            board,
            emergencies,
            pos,
            rng.randint(*_STANDARD_EMERGENCY_POINTS),
            rng.randint(*_STANDARD_EMERGENCY_BONUS),
        )

    # 幹線に必要な接続口を含む形状を選び、初期の向きだけを崩す。
    facility_positions = (
        set(normal_facilities) | pocket_facilities | set(extra_emergencies)
    )
    # main_wires の列挙順は初期配線への乱数の割り当てに影響する。
    for pos in main_wires:
        required_mask = _required_wire_mask(
            pos,
            edges,
            plant_set,
            facility_positions,
            pocket_switches,
        )
        shape = _mask_to_shape(rng, required_mask)
        if shape is None:
            return None
        board[pos[1]][pos[0]] = Wire(
            _maybe_scramble(rng, shape, scramble_prob=_MAIN_WIRE_SCRAMBLE_CHANCE)
        )

    for pocket in pockets:
        x, y = pocket.switch_position
        board[y][x] = Wire(_random_switch_mask(rng, pocket))

    # 6. 施設ごとの復旧コストで盤面を検査し、緊急施設の期限を設定する。
    rotation_costs = _estimate_rotation_costs(board, width, height, plants)
    for pos in facility_positions:
        dist = rotation_costs.get(pos)
        if dist is None or dist > turn_limit:
            return None

    for (x, y), facility in emergencies.items():
        dist = rotation_costs[(x, y)]
        # 期限に一定の余裕を持たせつつ、複数緊急施設間で優先度判断が生じるように設定する
        deadline = min(
            turn_limit,
            max(
                _MIN_EMERGENCY_DEADLINE, dist + rng.randint(*_EMERGENCY_DEADLINE_SLACK)
            ),
        )
        if dist > deadline:
            return None

        board[y][x] = EmergencyFacility(
            points=facility.points, deadline=deadline, bonus=facility.bonus
        )

    return Problem(tuple(tuple(row) for row in board), turn_limit)


def _has_balanced_occupancy(occupied: set[Coord], width: int, height: int) -> bool:
    """4象限のいずれにも最低限の占有マスがあるか検査する。"""
    mid_x, mid_y = width // 2, height // 2
    quadrant_counts = dict.fromkeys(_QUADRANTS, 0)
    for x, y in occupied:
        quadrant = (int(x >= mid_x), int(y >= mid_y))
        quadrant_counts[quadrant] += 1
    minimum_per_quadrant = max(
        _MIN_OCCUPIED_PER_QUADRANT,
        width * height // _QUADRANT_OCCUPANCY_AREA_DIVISOR,
    )

    return min(quadrant_counts.values()) >= minimum_per_quadrant


def _rotate_local(pos: Coord, rot: int) -> Coord:
    """ローカル座標 (dx, dy) を時計回りに 90*rot 度回転する。"""
    x, y = pos
    for _ in range(rot % _ROTATIONS_PER_CYCLE):
        x, y = -y, x

    return (x, y)


def _transform_offsets(
    offsets: tuple[Coord, ...], center: Coord, rotation: int
) -> tuple[Coord, ...]:
    """相対座標を時計回りに回転し、center を原点とする盤面座標へ変換する。"""

    cx, cy = center
    return tuple(
        (cx + dx, cy + dy)
        for dx, dy in (_rotate_local(offset, rotation) for offset in offsets)
    )


def _rotate_mask(mask: WireMask, rot: int) -> WireMask:
    """接続マスクを時計回りに 90*rot 度回転する。"""

    order = (UP, RIGHT, DOWN, LEFT)
    shifted = 0
    for idx, bit in enumerate(order):
        if mask & bit:
            shifted |= order[(idx + rot) % _ROTATIONS_PER_CYCLE]

    return shifted


def _place_pockets(
    rng: Random, width: int, height: int, pocket_kinds: list[str]
) -> list[_PlacedPocket] | None:
    """盤面の四象限それぞれに排他的ボトルネックポケットを分散配置する。"""

    placed: list[_PlacedPocket] = []
    used_cells: set[Coord] = set()
    reserved_cells: set[Coord] = set()

    quadrants = list(_QUADRANTS)
    rng.shuffle(quadrants)
    mid_x = width // 2
    mid_y = height // 2

    for idx, kind in enumerate(pocket_kinds):
        spec = _POCKET_TEMPLATES[kind]
        qx, qy = quadrants[idx % len(quadrants)]
        x_lo, x_hi = _pocket_axis_bounds(width, mid_x, qx)
        y_lo, y_hi = _pocket_axis_bounds(height, mid_y, qy)

        for attempt in range(_POCKET_ATTEMPTS):
            # 指定象限で見つからなければ、盤面全体から候補を選び直す。
            if attempt < _POCKET_QUADRANT_ATTEMPTS and x_lo <= x_hi and y_lo <= y_hi:
                cx = rng.randint(x_lo, x_hi)
                cy = rng.randint(y_lo, y_hi)
            else:
                margin = _POCKET_BORDER_MARGIN
                cx = rng.randint(margin, width - 1 - margin)
                cy = rng.randint(margin, height - 1 - margin)
            rot = rng.randrange(_ROTATIONS_PER_CYCLE)

            if any(
                abs(cx - p.switch_position[0]) + abs(cy - p.switch_position[1])
                < _POCKET_MIN_SEPARATION
                for p in placed
            ):
                continue

            # テンプレートを回転し、切替配線の候補座標を基準に平行移動する。
            center = (cx, cy)
            entrances = _transform_offsets(spec.entrances, center, rot)
            facilities = _transform_offsets(spec.facilities, center, rot)
            transformed_empty = _transform_offsets(spec.reserved_empty, center, rot)
            # 盤面外の予約空きマスは実際には使用されないので切り捨てる。
            reserved_empty = tuple(
                (hx, hy)
                for hx, hy in transformed_empty
                if 0 <= hx < width and 0 <= hy < height
            )

            pocket_cells = {(cx, cy), *entrances, *facilities}
            # 入口はメイン盤面に接続しやすいよう外周1マス内側までに留める
            if any(
                not (1 <= ex < width - 1 and 1 <= ey < height - 1)
                for ex, ey in entrances
            ):
                continue
            if any(not (0 <= fx < width and 0 <= fy < height) for fx, fy in facilities):
                continue
            # ポケット本体と他のポケットの予約空きマスは重ねない。
            # 予約空きマス同士は共有できる。
            if pocket_cells & (used_cells | reserved_cells):
                continue
            if set(reserved_empty) & used_cells:
                continue

            placed.append(
                _PlacedPocket(
                    kind=kind,
                    switch_position=(cx, cy),
                    switch_mask=_rotate_mask(spec.switch_mask, rot),
                    entrances=entrances,
                    facilities=facilities,
                    reserved_empty=reserved_empty,
                )
            )
            used_cells |= pocket_cells
            reserved_cells |= set(reserved_empty)
            break
        else:
            return None

    return placed


def _pocket_axis_bounds(size: int, midpoint: int, half: int) -> tuple[int, int]:
    """ポケットの中心が入る半面の範囲を両端を含めて返す。"""
    margin = _POCKET_BORDER_MARGIN
    last = size - 1 - margin

    if half == 0:
        return margin, max(margin, midpoint - margin)

    return min(last, midpoint + 1), last


def _place_plants(
    rng: Random,
    width: int,
    height: int,
    count: int,
    forbidden: set[Coord],
    pocket_entrances: set[Coord],
) -> list[Coord] | None:
    """複数の発電所を別々の象限・外周寄りへ分散配置する。"""

    candidates = [
        (x, y)
        for y in range(height)
        for x in range(width)
        if (x, y) not in forbidden
        and all(
            abs(x - ex) + abs(y - ey) >= _PLANT_ENTRANCE_MIN_DISTANCE
            for ex, ey in pocket_entrances
        )
    ]
    mid_x, mid_y = width // 2, height // 2

    # 異なる象限を割り当て、なるべく外周寄りのマスを優先する
    quads = list(_QUADRANTS)
    rng.shuffle(quads)
    selected_quads = quads[:count]

    def _edge_score(pos: Coord) -> tuple[int, float]:
        px, py = pos
        border_dist = min(px, width - 1 - px, py, height - 1 - py)
        return (border_dist, rng.random())

    plants: list[Coord] = []
    for qx, qy in selected_quads:
        q_cands = [
            pos
            for pos in candidates
            if (pos[0] < mid_x) == (qx == 0)
            and (pos[1] < mid_y) == (qy == 0)
            and all(
                abs(pos[0] - px) + abs(pos[1] - py) >= _PLANT_MIN_SEPARATION
                for px, py in plants
            )
        ]
        if q_cands:
            q_cands.sort(key=_edge_score)
            # 上位外周候補からランダムに1つ選ぶ
            plants.append(
                rng.choice(
                    q_cands[: max(1, len(q_cands) // _PLANT_OUTER_CANDIDATE_DIVISOR)]
                )
            )

    if len(plants) == count:
        return plants

    # 象限ごとの配置に失敗した場合は、全候補から距離条件を段階的に緩めて選び直す。
    rng.shuffle(candidates)
    for min_dist in _PLANT_FALLBACK_SEPARATIONS:
        plants = []
        for pos in candidates:
            if all(
                abs(pos[0] - px) + abs(pos[1] - py) >= min_dist for px, py in plants
            ):
                plants.append(pos)
                if len(plants) == count:
                    return plants
    return None


def _build_main_network(
    rng: Random,
    width: int,
    height: int,
    plants: list[Coord],
    pockets: list[_PlacedPocket],
    blocked: set[Coord],
) -> tuple[set[Coord], set[_Edge]]:
    """発電所とポケット入口を結ぶ木構造を作り、さらにループ候補の辺を追加する。"""

    entrances = [e for p in pockets for e in p.entrances]
    main_wires: set[Coord] = set(entrances)
    edges: set[_Edge] = set()
    connected_nodes: set[Coord] = {plants[0]}

    # 各ターミナル（残りの発電所・全ポケット入口）を既存網に接続する
    targets = plants[1:] + entrances
    rng.shuffle(targets)

    for target in targets:
        if target in connected_nodes:
            continue
        # 発電所への経路では、未接続の入口も通行禁止にする。
        # 入口への経路では、ほかの入口を途中の配線として通ることも許す。
        path_blocked = blocked if target in main_wires else blocked | main_wires
        path = _random_bfs_path(
            rng,
            width,
            height,
            starts=connected_nodes,
            target=target,
            blocked=path_blocked,
        )
        if path is None:
            return set(), set()
        for a, b in pairwise(path):
            edges.add(frozenset((a, b)))
            connected_nodes.add(a)
            connected_nodes.add(b)
            if a not in plants:
                main_wires.add(a)
            if b not in plants:
                main_wires.add(b)

    _add_network_loops(
        rng, width, height, plants, entrances, blocked, main_wires, edges
    )

    # すべてのポケット入口が少なくとも1本の接続辺を持つことを確認する。
    for entrance in entrances:
        if not any(entrance in edge for edge in edges):
            return set(), set()

    return main_wires, edges


def _add_network_loops(
    rng: Random,
    width: int,
    height: int,
    plants: list[Coord],
    entrances: list[Coord],
    blocked: set[Coord],
    main_wires: set[Coord],
    edges: set[_Edge],
) -> None:
    """既存網の配線間に迂回路を追加し、配線集合と接続辺を更新する。"""

    # ポケット入口を端点候補から除き、追加済みの迂回路の途中も次の端点には使わない。
    # 端点間の距離と迂回路の長さに上下限を設け、局所的すぎる経路や長すぎる経路を避ける。
    wire_list = sorted(main_wires - set(entrances))
    rng.shuffle(wire_list)
    min_endpoint_distance, max_endpoint_distance = _LOOP_ENDPOINT_DISTANCE
    min_path_cells, max_path_cells = _LOOP_PATH_CELL_COUNT
    loops_added = 0
    for i in range(len(wire_list)):
        if loops_added >= _MAX_LOOPS:
            break
        start = wire_list[i]
        for j in range(i + 1, min(len(wire_list), i + 1 + _LOOP_GOAL_LOOKAHEAD)):
            goal = wire_list[j]
            manhattan = abs(start[0] - goal[0]) + abs(start[1] - goal[1])
            if not (min_endpoint_distance <= manhattan <= max_endpoint_distance):
                continue
            if frozenset((start, goal)) in edges:
                continue
            loop_path = _random_bfs_path(
                rng,
                width,
                height,
                starts={start},
                target=goal,
                blocked=blocked | (main_wires - {start, goal}),
            )
            if (
                loop_path is not None
                and min_path_cells <= len(loop_path) <= max_path_cells
            ):
                for a, b in pairwise(loop_path):
                    edges.add(frozenset((a, b)))
                    if a not in plants:
                        main_wires.add(a)
                    if b not in plants:
                        main_wires.add(b)
                loops_added += 1
                break


def _random_bfs_path(
    rng: Random,
    width: int,
    height: int,
    starts: set[Coord],
    target: Coord,
    blocked: set[Coord],
) -> list[Coord] | None:
    """複数の始点から目標までの最短経路を求める。

    始点と目標は通行禁止集合に含まれていてもよい。
    同じ長さの経路が複数ある場合、隣接マスを探索する順序で選ばれる。
    """

    # 同じ seed での再現性のため、複数の始点は座標順にキューへ入れる。
    queue: deque[Coord] = deque(sorted(starts))
    # parent は訪問済み判定と、目標から始点へ経路を復元するために使う。
    parent: dict[Coord, Coord | None] = dict.fromkeys(starts, None)

    while queue:
        cur = queue.popleft()
        if cur == target:
            path: list[Coord] = []
            node: Coord | None = cur
            while node is not None:
                path.append(node)
                node = parent[node]
            path.reverse()
            return path

        cx, cy = cur
        neighbors = [(cx + dx, cy + dy) for dx, dy, _, _ in _DIRECTIONS]
        rng.shuffle(neighbors)
        for nx, ny in neighbors:
            nxt = (nx, ny)
            if not (0 <= nx < width and 0 <= ny < height) or nxt in parent:
                continue
            if nxt in blocked and nxt != target:
                continue
            parent[nxt] = cur
            queue.append(nxt)

    return None


def _extend_spurs(
    rng: Random,
    width: int,
    height: int,
    main_wires: set[Coord],
    edges: set[_Edge],
    forbidden: set[Coord],
) -> None:
    """幹線から空きマスへ1〜2マスの支線を伸ばし、配線集合と接続辺を更新する。"""

    occupied_or_reserved = main_wires | forbidden
    remaining_spurs = rng.randint(*_SPUR_COUNT_RANGE)
    # 支線を追加する前の密度で起点を並べ、同じ密度なら乱数で優先順位を決める。
    # 座標順で列挙してから乱数を割り当て、同じ seed で順序を再現できるようにする。
    wire_candidates = sorted(main_wires)
    wire_candidates.sort(
        key=lambda pos: (
            _local_density(pos, width, height, occupied_or_reserved),
            rng.random(),
        )
    )

    for base in wire_candidates:
        if remaining_spurs <= 0:
            break
        if _wire_degree(base, edges) > _SPUR_BASE_MAX_DEGREE:
            continue

        dirs = list(_DIRECTIONS)
        rng.shuffle(dirs)
        for dx, dy, _, _ in dirs:
            nxt = (base[0] + dx, base[1] + dy)
            if (
                0 <= nxt[0] < width
                and 0 <= nxt[1] < height
                and nxt not in forbidden
                and nxt not in main_wires
            ):
                main_wires.add(nxt)
                edges.add(frozenset((base, nxt)))
                remaining_spurs -= 1

                # 2 マス目も空きがあれば伸ばして領域を広げる
                if rng.random() < _SPUR_EXTENSION_CHANCE:
                    nxt2 = (nxt[0] + dx, nxt[1] + dy)
                    if (
                        0 <= nxt2[0] < width
                        and 0 <= nxt2[1] < height
                        and nxt2 not in forbidden
                        and nxt2 not in main_wires
                    ):
                        main_wires.add(nxt2)
                        edges.add(frozenset((nxt, nxt2)))
                break


def _place_main_facilities(
    rng: Random,
    width: int,
    height: int,
    main_wires: set[Coord],
    edges: set[_Edge],
    forbidden: set[Coord],
) -> tuple[dict[Coord, int], list[Coord]]:
    """幹線・支線に隣接する場所から通常施設と緊急施設の配置先を選ぶ。"""

    occupied_or_reserved = main_wires | forbidden

    # 配線に隣接する空きマスを施設候補として集める。
    # 同じ空きマスが複数の配線に接しているときは、最初に見つけた配線の次数を使う。
    # 候補の優先順位はその次数、周辺の密度、乱数の順。
    wire_degrees = {pos: _wire_degree(pos, edges) for pos in main_wires}
    facility_candidates: list[tuple[int, int, float, Coord]] = []
    seen_positions: set[Coord] = set()
    for wx, wy in sorted(main_wires):
        for dx, dy, _, _ in _DIRECTIONS:
            fx, fy = wx + dx, wy + dy
            pos = (fx, fy)
            if (
                not (0 <= fx < width and 0 <= fy < height)
                or pos in forbidden
                or pos in main_wires
                or pos in seen_positions
            ):
                continue
            seen_positions.add(pos)
            local_density = _local_density(pos, width, height, occupied_or_reserved)
            facility_candidates.append(
                (wire_degrees[(wx, wy)], local_density, rng.random(), pos)
            )

    facility_candidates.sort(key=lambda item: (item[0], item[1], item[2]))

    # 通常施設の目標数まで候補を採用し、途中で一部を緊急施設にする。
    target_normal = rng.randint(*_NORMAL_FACILITY_TARGET_RANGE)
    normal_facilities: dict[Coord, int] = {}
    extra_emergencies: list[Coord] = []

    for _, _, _, pos in facility_candidates:
        if len(normal_facilities) >= target_normal:
            break
        if (
            len(extra_emergencies) < _MAX_EXTRA_EMERGENCIES
            and rng.random() < _EXTRA_EMERGENCY_CHANCE
        ):
            extra_emergencies.append(pos)
        else:
            normal_facilities[pos] = rng.randint(*_NORMAL_FACILITY_POINTS)

    return normal_facilities, extra_emergencies


def _wire_degree(pos: Coord, edges: set[_Edge]) -> int:
    x, y = pos
    return sum(
        frozenset((pos, (x + dx, y + dy))) in edges for dx, dy, _, _ in _DIRECTIONS
    )


def _local_density(pos: Coord, width: int, height: int, occupied: set[Coord]) -> int:
    """指定座標を中心とした正方形の範囲内にある占有マスを数える。"""
    x, y = pos
    radius = _DENSITY_RADIUS
    return sum(
        (nx, ny) in occupied
        for ny in range(max(0, y - radius), min(height, y + radius + 1))
        for nx in range(max(0, x - radius), min(width, x + radius + 1))
    )


def _populate_pocket_facilities(
    rng: Random,
    pocket: _PlacedPocket,
    emergencies: dict[Coord, EmergencyFacility],
    board: list[list[Cell]],
) -> None:
    """排他的ボトルネックポケット内の施設タイプと点数を割り当てる。"""

    positions = list(pocket.facilities)
    rng.shuffle(positions)

    if pocket.kind == "T_mux":
        # 3 施設中 2 施設に給電できる。3 番目は蓄電または通常施設にする。
        (bx, by), emergency_pos, (x, y) = positions
        board[by][bx] = BatteryFacility(
            points=rng.randint(*_T_MUX_BATTERY_POINTS),
            capacity=rng.randint(*_T_MUX_FIRST_BATTERY_CAPACITY),
        )
        _place_emergency(
            board,
            emergencies,
            emergency_pos,
            rng.randint(*_STANDARD_EMERGENCY_POINTS),
            rng.randint(*_STANDARD_EMERGENCY_BONUS),
        )
        if rng.random() < _T_MUX_SECOND_BATTERY_CHANCE:
            board[y][x] = BatteryFacility(
                points=rng.randint(*_T_MUX_BATTERY_POINTS),
                capacity=rng.randint(*_T_MUX_SECOND_BATTERY_CAPACITY),
            )
        else:
            board[y][x] = Facility(points=rng.randint(*_T_MUX_NORMAL_POINTS))
        return

    # L 字と直線のポケットは 2 施設の片方に給電する。
    (bx, by), (x, y) = positions
    board[by][bx] = BatteryFacility(
        points=rng.randint(*_SWITCH_BATTERY_POINTS),
        capacity=rng.randint(*_SWITCH_BATTERY_CAPACITY),
    )
    if pocket.kind == "L_switch":
        if rng.random() < _L_SWITCH_EMERGENCY_CHANCE:
            _place_emergency(
                board,
                emergencies,
                (x, y),
                rng.randint(*_STANDARD_EMERGENCY_POINTS),
                rng.randint(*_L_SWITCH_EMERGENCY_BONUS),
            )
        else:
            board[y][x] = Facility(points=rng.randint(*_L_SWITCH_NORMAL_POINTS))
    else:
        _place_emergency(
            board,
            emergencies,
            (x, y),
            rng.randint(*_DUAL_EMERGENCY_POINTS),
            rng.randint(*_DUAL_EMERGENCY_BONUS),
        )


def _place_emergency(
    board: list[list[Cell]],
    emergencies: dict[Coord, EmergencyFacility],
    pos: Coord,
    points: int,
    bonus: int,
) -> None:
    x, y = pos
    facility = EmergencyFacility(points, _PROVISIONAL_DEADLINE, bonus)
    board[y][x] = facility
    emergencies[pos] = facility


def _required_wire_mask(
    pos: Coord,
    edges: set[_Edge],
    plants: set[Coord],
    facilities: set[Coord],
    pocket_switches: set[Coord],
) -> WireMask:
    """配線マスが必要とする接続口ビットマスクを計算する。"""

    mask = 0
    x, y = pos
    for dx, dy, outlet, _ in _DIRECTIONS:
        nxt = (x + dx, y + dy)
        if (
            frozenset((pos, nxt)) in edges
            or nxt in plants
            or nxt in facilities
            or nxt in pocket_switches
        ):
            mask |= outlet

    return mask


def _mask_to_shape(rng: Random, req: WireMask) -> WireMask | None:
    """必要な接続口集合を満たす配線形状（必要なら1ポート拡張）を返す。"""

    port_count = req.bit_count()
    if port_count == 0:
        return None
    if port_count == 1:
        # 1方向しか接続先がない場合は直交または対向ポートを追加して有効形状にする
        candidates = [bit for _, _, bit, _ in _DIRECTIONS if bit != req]
        return req | rng.choice(candidates)
    if port_count == 2:
        # 時々 T 字にして余剰ポート（選択肢や分岐候補）を持たせる
        if rng.random() < _EXTRA_WIRE_PORT_CHANCE:
            extra = [bit for _, _, bit, _ in _DIRECTIONS if not (req & bit)]
            return req | rng.choice(extra)
        return req
    if port_count == 3:
        return req

    return UP | RIGHT | DOWN | LEFT


def _maybe_scramble(rng: Random, shape: WireMask, scramble_prob: float) -> WireMask:
    """一定確率で形状内の別の向きに回転したマスクを返す。"""

    orientations = wire_orientations(shape)
    if len(orientations) <= 1 or rng.random() >= scramble_prob:
        return shape

    others = [m for m in orientations if m != shape]

    return rng.choice(others)


def _random_switch_mask(rng: Random, pocket: _PlacedPocket) -> WireMask:
    """ポケットの切替配線の初期向きをランダムに選ぶ。"""

    return rng.choice(wire_orientations(pocket.switch_mask))


def _estimate_rotation_costs(
    board: list[list[Cell]],
    width: int,
    height: int,
    plants: list[Coord],
) -> dict[Coord, int]:
    """初期盤面から各施設へ届く経路の回転コストを0-1 BFSで推定する。

    戻り値には発電所のコスト0も含める。探索状態には経路上の全配線の
    向きを保持しないため、同じ配線を異なる向きで再訪する経路も候補になる。
    復旧操作列そのものは検証しない。
    """

    # 探索状態は (配線の x, 配線の y, 給電側のポート)。
    state_costs: dict[tuple[int, int, WireMask], int] = {}
    queue: deque[tuple[int, int, WireMask]] = deque()
    cell_costs: dict[Coord, int] = {}

    # 発電所の隣の配線を、発電所側のポートからコスト0で探索開始する。
    # その配線自体を回転するコストは、次のセルへ出るときに加算する。
    for px, py in plants:
        cell_costs[(px, py)] = 0
        for dx, dy, _, inlet in _DIRECTIONS:
            nx, ny = px + dx, py + dy
            if not (0 <= nx < width and 0 <= ny < height):
                continue
            if isinstance(board[ny][nx], Wire):
                state = (nx, ny, inlet)
                state_costs[state] = 0
                queue.appendleft(state)

    while queue:
        x, y, inlet = queue.popleft()
        current_cost = state_costs[(x, y, inlet)]
        wire = board[y][x]
        assert isinstance(wire, Wire)
        initial_mask = wire.initial_mask
        orientations = wire_orientations(initial_mask)

        for dx, dy, outlet, next_inlet in _DIRECTIONS:
            # 入ってきた方向へは戻らず、別の接続口から進む。
            if outlet == inlet:
                continue
            nx, ny = x + dx, y + dy
            if not (0 <= nx < width and 0 <= ny < height):
                continue
            neighbor = board[ny][nx]

            if isinstance(neighbor, (NoneType, PowerPlant)):
                continue

            required_ports = inlet | outlet
            if not any((m & required_ports) == required_ports for m in orientations):
                continue
            # 現在の向きを使える遷移はコスト0、回転が必要ならコスト1。
            cost = 0 if (initial_mask & required_ports) == required_ports else 1
            next_cost = current_cost + cost

            match neighbor:
                case Wire():
                    # コスト0をキューの先頭、コスト1を末尾に積んで小さいコストから探索する。
                    next_state = (nx, ny, next_inlet)
                    previous_cost = state_costs.get(next_state)
                    if previous_cost is None or next_cost < previous_cost:
                        state_costs[next_state] = next_cost
                        if cost == 0:
                            queue.appendleft(next_state)
                        else:
                            queue.append(next_state)
                case _:
                    # 施設は経路の終点。先へ探索せず最小コストだけを記録する。
                    previous_cost = cell_costs.get((nx, ny))
                    if previous_cost is None or next_cost < previous_cost:
                        cell_costs[(nx, ny)] = next_cost

    return cell_costs


def _scrambled_wire(rng: Random, shape: WireMask) -> Wire:
    """指定した形状の配線をランダムな向きで置く。"""

    return Wire(rng.choice(wire_orientations(shape)))
