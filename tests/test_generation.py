"""生成器の再現性、競技設定、復旧経路、排他的ボトルネックを検査する。"""

from __future__ import annotations

from collections import deque

import pytest

from game_solver.game import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    BatteryFacility,
    EmergencyFacility,
    Facility,
    Game,
    GameEngine,
    PowerPlant,
    Rotate,
    Wire,
)
from game_solver.game.constants import BOARD_HEIGHT, BOARD_WIDTH, TURN_LIMIT
from game_solver.game.generation import (
    generate_competition_problem,
    generate_simple_problem,
)
from game_solver.game.wire import WireMask, wire_orientations

_DIRS: tuple[tuple[int, int, WireMask, WireMask], ...] = (
    (0, -1, UP, DOWN),
    (1, 0, RIGHT, LEFT),
    (0, 1, DOWN, UP),
    (-1, 0, LEFT, RIGHT),
)


def test_game_uses_configured_competition_generator() -> None:
    """公式の競技設定で生成した問題をエンジンで開始できる。"""

    seed = 42
    problem = Game().create_problem(seed)
    assert problem == generate_competition_problem(
        seed, BOARD_WIDTH, BOARD_HEIGHT, TURN_LIMIT
    )
    assert (problem.width, problem.height, problem.turn_limit) == (16, 16, 40)
    engine = GameEngine(problem)
    assert engine.problem is problem
    assert engine.initial_state().turn == 0


@pytest.mark.parametrize(
    ("width", "height", "turn_limit"), [(12, 12, 24), (16, 16, 40)]
)
def test_competition_facilities_can_each_be_restored(
    width: int, height: int, turn_limit: int
) -> None:
    """全施設を公式エンジンで期限内に個別復旧でき、複数発電所を持つことを確認する。"""

    for seed in range(25):
        problem = generate_competition_problem(
            seed, width=width, height=height, turn_limit=turn_limit
        )
        engine = GameEngine(problem)

        plant_count = sum(
            1 for row in problem.board for cell in row if isinstance(cell, PowerPlant)
        )
        assert plant_count >= 2

        # 0-1 BFS で各施設までの最短回転手順を求める
        dist: dict[tuple[int, int, WireMask], int] = {}
        parent: dict[
            tuple[int, int, WireMask], tuple[tuple[int, int, WireMask], WireMask] | None
        ] = {}
        dq: deque[tuple[int, int, WireMask]] = deque()

        for y, row in enumerate(problem.board):
            for x, cell in enumerate(row):
                if not isinstance(cell, PowerPlant):
                    continue
                for dx, dy, _, inlet in _DIRS:
                    nx, ny = x + dx, y + dy
                    if (
                        0 <= nx < width
                        and 0 <= ny < height
                        and isinstance(problem.board[ny][nx], Wire)
                    ):
                        st = (nx, ny, inlet)
                        dist[st] = 0
                        parent[st] = None
                        dq.appendleft(st)

        fac_best: dict[
            tuple[int, int], tuple[int, tuple[int, int, WireMask], WireMask]
        ] = {}
        while dq:
            x, y, inlet = dq.popleft()
            d = dist[(x, y, inlet)]
            wire = problem.board[y][x]
            assert isinstance(wire, Wire)
            cur_mask = wire.initial_mask
            orients = wire_orientations(cur_mask)

            for dx, dy, outlet, next_inlet in _DIRS:
                if outlet == inlet:
                    continue
                nx, ny = x + dx, y + dy
                if not (0 <= nx < width and 0 <= ny < height):
                    continue
                nxt = problem.board[ny][nx]
                if nxt is None or isinstance(nxt, PowerPlant):
                    continue

                needed = inlet | outlet
                valid = [m for m in orients if (m & needed) == needed]
                if not valid:
                    continue

                cost = 0 if (cur_mask & needed) == needed else 1
                chosen = cur_mask if cost == 0 else valid[0]
                nd = d + cost

                if isinstance(nxt, Wire):
                    nst = (nx, ny, next_inlet)
                    if nst not in dist or nd < dist[nst]:
                        dist[nst] = nd
                        parent[nst] = ((x, y, inlet), chosen)
                        if cost == 0:
                            dq.appendleft(nst)
                        else:
                            dq.append(nst)
                elif (nx, ny) not in fac_best or nd < fac_best[(nx, ny)][0]:
                    fac_best[(nx, ny)] = (nd, (x, y, inlet), chosen)

        facility_count = 0
        for y, row in enumerate(problem.board):
            for x, cell in enumerate(row):
                if not isinstance(cell, (Facility, BatteryFacility, EmergencyFacility)):
                    continue
                facility_count += 1
                assert (x, y) in fac_best

                _, prev_st, last_mask = fac_best[(x, y)]
                steps: list[Rotate] = []
                cur_st: tuple[int, int, WireMask] | None = prev_st
                mask = last_mask
                while cur_st is not None:
                    cx, cy, _ = cur_st
                    cur_cell = problem.board[cy][cx]
                    assert isinstance(cur_cell, Wire)
                    if cur_cell.initial_mask != mask:
                        steps.append(Rotate(cx, cy, mask))
                    pinfo = parent[cur_st]
                    if pinfo is None:
                        break
                    cur_st, mask = pinfo
                steps.reverse()

                state = engine.initial_state()
                for action in steps:
                    if engine.is_legal_action(state, action):
                        state = engine.apply_action(state, action)

                assert (x, y) in engine.powered_cells(state)
                assert state.turn <= turn_limit
                if isinstance(cell, EmergencyFacility):
                    assert max(1, state.turn) <= cell.deadline

        assert facility_count >= 12

        if (width, height) == (16, 16):
            mid_x, mid_y = width // 2, height // 2
            quad_counts = [0, 0, 0, 0]
            for y, row in enumerate(problem.board):
                for x, cell in enumerate(row):
                    if cell is not None:
                        quad_counts[
                            (0 if x < mid_x else 1) + (0 if y < mid_y else 2)
                        ] += 1
            assert min(quad_counts) >= 12


def test_competition_board_has_exclusive_bottlenecks() -> None:
    """盤面内に複数箇所の排他的ボトルネックが存在し、同時通電できないことを確認する。"""

    for seed in range(25):
        problem = generate_competition_problem(seed, 16, 16, 40)
        w, h = problem.width, problem.height
        exclusive_valves = 0

        for y in range(h):
            for x in range(w):
                cell = problem.board[y][x]
                if not isinstance(cell, Wire):
                    continue

                adj_wires: list[WireMask] = []
                adj_facilities: list[tuple[int, int, WireMask]] = []
                for dx, dy, outlet, _ in _DIRS:
                    nx, ny = x + dx, y + dy
                    if not (0 <= nx < w and 0 <= ny < h):
                        continue
                    ncell = problem.board[ny][nx]
                    if isinstance(ncell, (Wire, PowerPlant)):
                        adj_wires.append(outlet)
                    elif isinstance(
                        ncell, (Facility, BatteryFacility, EmergencyFacility)
                    ):
                        adj_facilities.append((nx, ny, outlet))

                if len(adj_facilities) < 2 or not adj_wires:
                    continue

                # 隣接施設が他に配線と接していない（この弁だけが唯一の給電経路）か確認
                isolated = True
                for fx, fy, _ in adj_facilities:
                    wire_neighbors = sum(
                        1
                        for dx, dy, _, _ in _DIRS
                        if 0 <= fx + dx < w
                        and 0 <= fy + dy < h
                        and isinstance(problem.board[fy + dy][fx + dx], Wire)
                    )
                    if wire_neighbors != 1:
                        isolated = False
                        break

                if not isolated:
                    continue

                # 弁のどの向きを選んでも「入口1つ以上 + 隣接施設すべて」を同時接続できないこと
                all_fac_mask = 0
                for _, _, f_out in adj_facilities:
                    all_fac_mask |= f_out
                can_power_all = any(
                    (m & all_fac_mask) == all_fac_mask
                    and any(m & w_out for w_out in adj_wires)
                    for m in wire_orientations(cell.initial_mask)
                )
                if not can_power_all:
                    exclusive_valves += 1

        assert exclusive_valves >= 3


def test_generation_does_not_use_global_random_state() -> None:
    """呼び出しの順序が生成結果に影響しないことを確認する。"""

    first = Game().create_problem(4)
    generate_simple_problem(5, 5, 4, 9)
    Game().create_problem(6)
    assert Game().create_problem(4) == first


def test_problem_visualization() -> None:
    """盤面の向きと施設設定を制御コードなしで表示する。"""

    problem = generate_simple_problem(42, 5, 4, 9)
    text = problem.visualize()
    assert "Problem (initial board)" in text
    assert "Turn limit: 9" in text
    assert "o" in text
    assert "B (1,1)  points=4  capacity=2" in text
    assert "E (1,3)  points=3  deadline=4  bonus=6" in text
    assert all(char.isprintable() or char == "\n" for char in text)
