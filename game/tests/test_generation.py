"""生成器の再現性、競技設定、復旧経路を検査する。"""

from __future__ import annotations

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
from game_solver.game.wire import wire_orientations


def test_game_uses_configured_competition_generator() -> None:
    """公式の競技設定で生成した問題をエンジンで開始できる。"""

    seed = 42
    problem = Game().create_problem(seed)
    assert problem == generate_competition_problem(
        seed, BOARD_WIDTH, BOARD_HEIGHT, TURN_LIMIT
    )
    assert (problem.width, problem.height, problem.turn_limit) == (
        BOARD_WIDTH,
        BOARD_HEIGHT,
        TURN_LIMIT,
    )
    engine = GameEngine(problem)
    assert engine.problem is problem
    assert engine.initial_state().turn == 0


@pytest.mark.parametrize(("width", "height", "turn_limit"), [(7, 5, 7), (10, 10, 25)])
def test_competition_facilities_can_each_be_restored(
    width: int, height: int, turn_limit: int
) -> None:
    """各施設の復旧手順を公式エンジンで再生し、地区内の排他性も確認する。"""

    for seed in range(20):
        problem = generate_competition_problem(
            seed, width=width, height=height, turn_limit=turn_limit
        )
        engine = GameEngine(problem)
        plant_x, trunk_y = next(
            (x, y)
            for y, row in enumerate(problem.board)
            for x, cell in enumerate(row)
            if isinstance(cell, PowerPlant)
        )
        step = 1 if plant_x == 0 else -1
        normal_points = 0
        facility_count = 0
        for y, row in enumerate(problem.board):
            for x, cell in enumerate(row):
                if not isinstance(cell, (Facility, BatteryFacility, EmergencyFacility)):
                    continue

                facility_count += 1
                branch = UP if y < trunk_y else DOWN
                selector_x = x
                special = not isinstance(cell, Facility)
                if special:
                    selector_x = next(
                        neighbor
                        for neighbor in (x - 1, x + 1)
                        if 0 <= neighbor < width
                        and isinstance(problem.board[y][neighbor], Wire)
                    )
                else:
                    normal_points += cell.points

                state = engine.initial_state()
                for trunk_x in range(plant_x + step, selector_x + step, step):
                    x_index = trunk_y * width + trunk_x
                    current = state.wire_masks[x_index]
                    if trunk_x == selector_x:
                        target = LEFT | RIGHT | branch
                    else:
                        target = next(
                            mask
                            for mask in wire_orientations(current)
                            if mask & (LEFT | RIGHT) == LEFT | RIGHT
                        )
                    if current != target:
                        state = engine.apply_action(
                            state, Rotate(trunk_x, trunk_y, target)
                        )

                if special:
                    spur_y = (y + trunk_y) // 2
                    if state.wire_masks[spur_y * width + selector_x] != UP | DOWN:
                        state = engine.apply_action(
                            state, Rotate(selector_x, spur_y, UP | DOWN)
                        )
                    inlet = DOWN if branch == UP else UP
                    outlet = LEFT if x < selector_x else RIGHT
                    target = inlet | outlet
                    if state.wire_masks[y * width + selector_x] != target:
                        state = engine.apply_action(
                            state, Rotate(selector_x, y, target)
                        )
                    assert (2 * selector_x - x, y) not in engine.powered_cells(state)

                assert (x, y) in engine.powered_cells(state)
                assert state.turn <= turn_limit

        assert 10 <= facility_count <= 12
        assert normal_points == 16
        assert len(problem.battery_positions) == len(problem.emergency_positions) == 2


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
