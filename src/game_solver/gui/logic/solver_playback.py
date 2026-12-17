"""ビジュアライザで再生するソルバの操作列を取得する。"""

from pathlib import Path

from game_solver.core import MatchResult, evaluate_solver
from game_solver.core.solver import load_solver
from game_solver.game import Action, Game, Problem, Solver


def solve(path: Path, problem: Problem) -> MatchResult[Problem, Action]:
    """指定盤面でソルバを実行し、開発用の再生結果を返す。"""

    try:
        solver = load_solver(path.resolve(), Solver)
    except Exception as exc:
        raise ValueError(f"setup_error: {type(exc).__name__}: {exc}") from exc

    return evaluate_solver(Game(), solver, problem)
