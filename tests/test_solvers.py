"""同梱ソルバーが共通の Solver 契約を満たすことを確かめる。"""

from __future__ import annotations

from collections.abc import Sequence
from copy import deepcopy

import pytest

from game_solver.game import (
    DOWN,
    LEFT,
    UP,
    BatteryFacility,
    EmergencyFacility,
    Facility,
    Game,
    PowerPlant,
    Problem,
    Solver,
    Wire,
)
from game_solver.solvers import (
    GreedySolver,
    PathGreedySolver,
    RandomSolver,
    RolloutSolver,
    StrategicBeamSolver,
)


@pytest.mark.parametrize(
    "solver_type",
    [GreedySolver, PathGreedySolver, RandomSolver, RolloutSolver, StrategicBeamSolver],
)
@pytest.mark.parametrize(
    "problem",
    [
        pytest.param(
            Problem(
                (
                    (None, BatteryFacility(points=4, capacity=2), None),
                    (PowerPlant(), Wire(UP | DOWN | LEFT), Facility(points=2)),
                    (None, EmergencyFacility(points=3, deadline=2, bonus=6), None),
                ),
                turn_limit=5,
            ),
            id="rotatable-wire",
        ),
        pytest.param(
            Problem(((PowerPlant(), Facility(points=2)),), turn_limit=3),
            id="wait-only",
        ),
    ],
)
def test_solver_returns_a_complete_legal_play(
    solver_type: type[Solver], problem: Problem
) -> None:
    """引数なしで生成し、問題を変更せずに終局までの合法手を返す。"""

    solver: Solver = solver_type()
    original_problem = deepcopy(problem)

    actions = solver.solve(problem)

    assert problem == original_problem
    assert isinstance(actions, Sequence)
    # 公式採点は違法な操作や過不足のある操作列を拒否する。
    Game().score(problem, actions)
