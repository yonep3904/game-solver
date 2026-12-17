"""seed から初期盤面を組み立てる。"""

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
class _PocketSpec:
    kind: str
    valve_shape: WireMask
    entrances: tuple[Coord, ...]
    facilities: tuple[Coord, ...]
    halo_empty: tuple[Coord, ...]


_POCKET_TEMPLATES: dict[str, _PocketSpec] = {
    # 入口から L 字で 2 施設を切り替える 1-of-2 ボトルネック
    "L_switch": _PocketSpec(
        kind="L_switch",
        valve_shape=UP | RIGHT,
        entrances=((-1, 0),),
        facilities=((0, -1), (0, 1)),
        halo_empty=((1, 0), (-1, -1), (1, -1), (0, -2), (-1, 1), (1, 1), (0, 2)),
    ),
    # 入口から T 字で 3 施設中 2 施設まで同時通電できる 2-of-3 ボトルネック
    "T_mux": _PocketSpec(
        kind="T_mux",
        valve_shape=UP | RIGHT | DOWN,
        entrances=((-1, 0),),
        facilities=((0, -1), (0, 1), (1, 0)),
        halo_empty=((-1, -1), (1, -1), (0, -2), (-1, 1), (1, 1), (0, 2), (2, 0)),
    ),
    # 南と西の 2 系統の給電から直線配線で 1 施設を選ぶ両給電ボトルネック
    "Straight_dual": _PocketSpec(
        kind="Straight_dual",
        valve_shape=UP | DOWN,
        entrances=((0, 1), (-1, 0)),
        facilities=((0, -1), (1, 0)),
        halo_empty=((-1, -1), (1, -1), (0, -2), (1, 1), (2, 0)),
    ),
}


@dataclass(frozen=True, slots=True)
class _PlacedPocket:
    kind: str
    valve: Coord
    valve_shape: WireMask
    entrances: tuple[Coord, ...]
    facilities: tuple[Coord, ...]
    halo_empty: tuple[Coord, ...]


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
    """1回分のレイアウト試行を行い、全施設が期限内に復旧可能なら Problem を返す。"""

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

    # 予約領域を集計する（ポケット内の施設周辺は配線・発電所を置かない）
    pocket_valves = {p.valve for p in pockets}
    pocket_facilities = {pos for p in pockets for pos in p.facilities}
    pocket_entrances = {pos for p in pockets for pos in p.entrances}
    halo_empty = {pos for p in pockets for pos in p.halo_empty}
    occupied_by_pockets = pocket_valves | pocket_facilities | pocket_entrances
    blocked_for_main = pocket_valves | pocket_facilities | halo_empty

    # 2. 複数の発電所を互いに離して配置する
    plant_count = _LARGE_PLANT_COUNT if is_large_board else _STANDARD_PLANT_COUNT
    plants = _place_plants(
        rng,
        width,
        height,
        plant_count,
        occupied_by_pockets | halo_empty,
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

    # 4. 短い支線（スパー）と通常施設（＋任意の独立緊急施設）を配置する
    normal_facilities, extra_emergencies = _place_main_facilities(
        rng,
        width,
        height,
        main_wires,
        edges,
        blocked_for_main | plant_set | pocket_entrances,
        pocket_facilities,
    )
    if len(normal_facilities) < _MIN_NORMAL_FACILITIES:
        return None

    # 盤面全体の4象限すべてがバランスよく使われているか検査する
    all_used = (
        main_wires
        | plant_set
        | pocket_valves
        | pocket_facilities
        | set(normal_facilities)
        | set(extra_emergencies)
    )
    mid_x, mid_y = width // 2, height // 2
    quad_counts = dict.fromkeys(_QUADRANTS, 0)
    for ux, uy in all_used:
        quadrant = (int(ux >= mid_x), int(uy >= mid_y))
        quad_counts[quadrant] += 1
    min_per_quad = max(
        _MIN_OCCUPIED_PER_QUADRANT,
        width * height // _QUADRANT_OCCUPANCY_AREA_DIVISOR,
    )

    if min(quad_counts.values()) < min_per_quad:
        return None

    # 5. 各配線マスの必要接続口から形状を確定し、目標マスクと初期スクランブルを作る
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

    # 配線セルの必要ポート集計
    facility_positions = (
        set(normal_facilities) | pocket_facilities | set(extra_emergencies)
    )
    for pos in main_wires:
        req = _required_wire_mask(
            pos,
            edges,
            plant_set,
            facility_positions,
            pocket_valves,
        )
        shape = _mask_to_shape(rng, req)
        if shape is None:
            return None
        board[pos[1]][pos[0]] = Wire(
            _maybe_scramble(rng, shape, scramble_prob=_MAIN_WIRE_SCRAMBLE_CHANCE)
        )

    for pocket in pockets:
        board[pocket.valve[1]][pocket.valve[0]] = Wire(_scrambled_valve(rng, pocket))

    # 6. 0-1 BFS で全施設の最短復旧手数を検証し、緊急施設の期限を設定する
    dists = _min_rotations_to_cells(board, width, height, plants)
    for pos in facility_positions:
        dist = dists.get(pos)
        if dist is None or dist > turn_limit:
            return None

    for (x, y), facility in emergencies.items():
        dist = dists[(x, y)]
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


def _rotate_local(pos: Coord, rot: int) -> Coord:
    """ローカル座標 (dx, dy) を時計回りに 90*rot 度回転する。"""
    x, y = pos
    for _ in range(rot % _ROTATIONS_PER_CYCLE):
        x, y = -y, x

    return (x, y)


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
    used_halos: set[Coord] = set()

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
                abs(cx - p.valve[0]) + abs(cy - p.valve[1]) < _POCKET_MIN_SEPARATION
                for p in placed
            ):
                continue

            entrances = tuple(
                (cx + dx, cy + dy)
                for dx, dy in (_rotate_local(c, rot) for c in spec.entrances)
            )
            facilities = tuple(
                (cx + dx, cy + dy)
                for dx, dy in (_rotate_local(c, rot) for c in spec.facilities)
            )
            raw_halo = tuple(
                (cx + dx, cy + dy)
                for dx, dy in (_rotate_local(c, rot) for c in spec.halo_empty)
            )
            halo_in = tuple(
                (hx, hy) for hx, hy in raw_halo if 0 <= hx < width and 0 <= hy < height
            )

            core = {(cx, cy), *entrances, *facilities}
            # 入口はメイン盤面に接続しやすいよう外周1マス内側までに留める
            if any(
                not (1 <= ex < width - 1 and 1 <= ey < height - 1)
                for ex, ey in entrances
            ):
                continue
            if any(not (0 <= fx < width and 0 <= fy < height) for fx, fy in facilities):
                continue
            if core & (used_cells | used_halos):
                continue
            if set(halo_in) & used_cells:
                continue

            placed.append(
                _PlacedPocket(
                    kind=kind,
                    valve=(cx, cy),
                    valve_shape=_rotate_mask(spec.valve_shape, rot),
                    entrances=entrances,
                    facilities=facilities,
                    halo_empty=halo_in,
                )
            )
            used_cells |= core
            used_halos |= set(halo_in)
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
) -> tuple[set[Coord], set[frozenset[Coord]]]:
    """発電所とポケット入口を結ぶ木構造を作り、さらにループ候補の辺を追加する。"""

    entrances = [e for p in pockets for e in p.entrances]
    main_wires: set[Coord] = set(entrances)
    edges: set[frozenset[Coord]] = set()
    connected_nodes: set[Coord] = {plants[0]}

    # 各ターミナル（残りの発電所・全ポケット入口）を既存網に接続する
    targets = plants[1:] + entrances
    rng.shuffle(targets)

    for target in targets:
        if target in connected_nodes:
            continue
        path = _random_bfs_path(
            rng,
            width,
            height,
            starts=connected_nodes,
            target=target,
            blocked=blocked,
            existing_wires=main_wires,
            allow_target_wire=target in main_wires,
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

    # 既存網の離れた2点間にループ（迂回路）を追加して複数ルートを作る
    # 特に空白が多い領域側へ回るループ・外周寄りループも作りやすくする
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
            loop_path = _loop_bfs_path(
                rng,
                width,
                height,
                start=start,
                goal=goal,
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

    # ポケット入口の配線自身は、メイン網の1本以上に接続されていることを保証する
    for ent in entrances:
        if not any(ent in edge for edge in edges):
            return set(), set()

    return main_wires, edges


def _random_bfs_path(
    rng: Random,
    width: int,
    height: int,
    starts: set[Coord],
    target: Coord,
    blocked: set[Coord],
    existing_wires: set[Coord],
    *,
    allow_target_wire: bool,
) -> list[Coord] | None:
    """既設配線や障害物を避けつつランダムタイブレーク付き最短経路を求める。"""

    queue: deque[Coord] = deque(sorted(starts))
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
            # 既設の別入口や配線を不用意に横切りすぎないよう、目標以外は未占有マスを優先
            if nxt != target and nxt in existing_wires and not allow_target_wire:
                continue
            parent[nxt] = cur
            queue.append(nxt)

    return None


def _loop_bfs_path(
    rng: Random,
    width: int,
    height: int,
    start: Coord,
    goal: Coord,
    blocked: set[Coord],
) -> list[Coord] | None:
    """既存配線を通らずに2点を結ぶ迂回路を探す。"""

    queue: deque[Coord] = deque([start])
    parent: dict[Coord, Coord | None] = {start: None}

    while queue:
        cur = queue.popleft()
        if cur == goal:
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
            if nxt in blocked and nxt != goal:
                continue
            parent[nxt] = cur
            queue.append(nxt)

    return None


def _place_main_facilities(
    rng: Random,
    width: int,
    height: int,
    main_wires: set[Coord],
    edges: set[frozenset[Coord]],
    forbidden: set[Coord],
    pocket_facilities: set[Coord],
) -> tuple[dict[Coord, int], list[Coord]]:
    """疎な領域を優先しつつ支線（スパー）と通常・緊急施設を盤面全体へ配置する。"""

    # 周辺の占有数が少ない方向へ 1〜2 マスの支線を伸ばし、空き領域を埋める
    occupied_all = main_wires | forbidden | pocket_facilities
    spur_count = rng.randint(*_SPUR_COUNT_RANGE)
    # 起点を座標順に列挙してから、周辺の占有数とランダムな同順位判定で並べる。
    wire_candidates = sorted(main_wires)
    wire_candidates.sort(
        key=lambda pos: (_local_density(pos, width, height, occupied_all), rng.random())
    )
    for base in wire_candidates:
        if spur_count <= 0:
            break
        deg = _wire_degree(base, edges)
        if deg > _SPUR_BASE_MAX_DEGREE:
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
                occupied_all.add(nxt)
                spur_count -= 1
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
                        occupied_all.add(nxt2)
                break

    # 配線に隣接する空きマスを施設候補として集める（疎な象限・低次数配線を優先）
    wire_deg = {pos: _wire_degree(pos, edges) for pos in main_wires}
    slots: list[tuple[int, int, float, Coord]] = []
    seen_slots: set[Coord] = set()
    for wx, wy in sorted(main_wires):
        for dx, dy, _, _ in _DIRECTIONS:
            fx, fy = wx + dx, wy + dy
            pos = (fx, fy)
            if (
                not (0 <= fx < width and 0 <= fy < height)
                or pos in forbidden
                or pos in main_wires
                or pos in seen_slots
            ):
                continue
            seen_slots.add(pos)
            local_density = _local_density(pos, width, height, occupied_all)
            slots.append((wire_deg[(wx, wy)], local_density, rng.random(), pos))

    slots.sort(key=lambda item: (item[0], item[1], item[2]))
    target_normal = rng.randint(*_NORMAL_FACILITY_TARGET_RANGE)
    normal_facilities: dict[Coord, int] = {}
    extra_emergencies: list[Coord] = []

    for _, _, _, pos in slots:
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


def _wire_degree(pos: Coord, edges: set[frozenset[Coord]]) -> int:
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
    edges: set[frozenset[Coord]],
    plants: set[Coord],
    facilities: set[Coord],
    pocket_valves: set[Coord],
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
            or nxt in pocket_valves
        ):
            mask |= outlet

    return mask


def _mask_to_shape(rng: Random, req: WireMask) -> WireMask | None:
    """必要な接続口集合を満たす配線形状（必要なら1ポート拡張）を返す。"""

    pop = req.bit_count()
    if pop == 0:
        return None
    if pop == 1:
        # 1方向しか接続先がない場合は直交または対向ポートを追加して有効形状にする
        candidates = [bit for _, _, bit, _ in _DIRECTIONS if bit != req]
        return req | rng.choice(candidates)
    if pop == 2:
        # 時々 T 字にして余剰ポート（選択肢や分岐候補）を持たせる
        if rng.random() < _EXTRA_WIRE_PORT_CHANCE:
            extra = [bit for _, _, bit, _ in _DIRECTIONS if not (req & bit)]
            return req | rng.choice(extra)
        return req
    if pop == 3:
        return req

    return UP | RIGHT | DOWN | LEFT


def _maybe_scramble(rng: Random, shape: WireMask, scramble_prob: float) -> WireMask:
    """一定確率で形状内の別の向きに回転したマスクを返す。"""

    orientations = wire_orientations(shape)
    if len(orientations) <= 1 or rng.random() >= scramble_prob:
        return shape

    others = [m for m in orientations if m != shape]

    return rng.choice(others)


def _scrambled_valve(rng: Random, pocket: _PlacedPocket) -> WireMask:
    """ボトルネック弁の初期向きをランダムに選ぶ。"""

    return rng.choice(wire_orientations(pocket.valve_shape))


def _min_rotations_to_cells(
    board: list[list[Cell]],
    width: int,
    height: int,
    plants: list[Coord],
) -> dict[Coord, int]:
    """初期盤面から各セルに到達する最小回転回数（0-1 BFS）を求める。"""

    # 同じ配線でも給電側のポートによって進める方向が変わる。
    dist: dict[tuple[int, int, WireMask], int] = {}
    dq: deque[tuple[int, int, WireMask]] = deque()
    cell_min: dict[Coord, int] = {}

    for px, py in plants:
        cell_min[(px, py)] = 0
        for dx, dy, _, inlet in _DIRECTIONS:
            nx, ny = px + dx, py + dy
            if not (0 <= nx < width and 0 <= ny < height):
                continue
            if isinstance(board[ny][nx], Wire):
                state = (nx, ny, inlet)
                dist[state] = 0
                dq.appendleft(state)

    while dq:
        x, y, inlet = dq.popleft()
        d = dist[(x, y, inlet)]
        wire = board[y][x]
        assert isinstance(wire, Wire)
        cur_mask = wire.initial_mask
        orientations = wire_orientations(cur_mask)

        for dx, dy, outlet, next_inlet in _DIRECTIONS:
            if outlet == inlet:
                continue
            nx, ny = x + dx, y + dy
            if not (0 <= nx < width and 0 <= ny < height):
                continue
            nxt_cell = board[ny][nx]

            if isinstance(nxt_cell, (NoneType, PowerPlant)):
                continue

            needed = inlet | outlet
            if not any((m & needed) == needed for m in orientations):
                continue
            # 現在の向きを使える遷移は deque の先頭、回転が必要な遷移は末尾に積む。
            cost = 0 if (cur_mask & needed) == needed else 1
            nd = d + cost

            match nxt_cell:
                case Wire():
                    nxt_state = (nx, ny, next_inlet)
                    prev = dist.get(nxt_state)
                    if prev is None or nd < prev:
                        dist[nxt_state] = nd
                        if cost == 0:
                            dq.appendleft(nxt_state)
                        else:
                            dq.append(nxt_state)
                case _:
                    prev_c = cell_min.get((nx, ny))
                    if prev_c is None or nd < prev_c:
                        cell_min[(nx, ny)] = nd

    return cell_min


def _scrambled_wire(rng: Random, shape: WireMask) -> Wire:
    """指定した形状の配線をランダムな向きで置く。"""

    return Wire(rng.choice(wire_orientations(shape)))
