"""開発中のソルバーが固定の作業ディレクトリから補助モジュールを読み込めるか検査する。"""

import sys
from pathlib import Path

import pytest

from game_solver.core import solver as solver_module
from game_solver.game import Game, Solver, Wait


def test_load_solver_can_import_development_helpers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """solvers/ のパスを一度だけ追加し、解答時のインポートにも利用する。"""

    solver_dir = tmp_path / "solvers"
    solver_dir.mkdir()
    (solver_dir / "development_helper.py").write_text(
        "from game_solver.game import Wait\n"
        "def actions(problem):\n"
        "    return [Wait()] * problem.turn_limit\n",
        encoding="utf-8",
    )
    submission = tmp_path / "submission.py"
    submission.write_text(
        "from game_solver.game import Solver\n"
        "class SubmittedSolver(Solver):\n"
        "    def solve(self, problem):\n"
        "        from development_helper import actions\n"
        "        return actions(problem)\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(solver_module, "SOLVER_DIR", solver_dir)
    monkeypatch.setattr(sys, "path", sys.path.copy())

    try:
        first = solver_module.load_solver(submission, Solver)
        solver_module.load_solver(submission, Solver)
        problem = Game().create_problem(0)
        assert list(first.solve(problem)) == [Wait()] * problem.turn_limit
        assert sys.path.count(str(solver_dir.resolve())) == 1
    finally:
        sys.modules.pop("development_helper", None)
