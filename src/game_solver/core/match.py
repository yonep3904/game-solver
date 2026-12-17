"""ソルバーの実行時間を計測し、指定された問題の操作列を採点する。"""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Literal

from .game import GameBase
from .solver import SolverBase

type MatchStatus = Literal["ok", "solver_error", "invalid_actions"]


@dataclass(frozen=True, slots=True)
class MatchResult[ProblemT, ActionT]:
    """評価に使った問題と、その操作列・実測時間・得点を保持する。"""

    problem: ProblemT
    status: MatchStatus
    elapsed_sec: float
    score: int | None = None
    error: str = ""
    actions: tuple[ActionT, ...] | None = None


@dataclass(frozen=True, slots=True)
class Submission[ActionT]:
    """ソルバーが返した操作列と、操作列を確定するまでの実測時間。"""

    actions: tuple[ActionT, ...] | None
    elapsed_sec: float
    error: str = ""


def solve_submission[ProblemT, ActionT](
    solver: SolverBase[ProblemT, ActionT], problem: ProblemT
) -> Submission[ActionT]:
    """solve の呼び出しから操作列の具体化までの経過時間を測る。"""

    started_at = perf_counter()
    try:
        # ジェネレータの遅延評価を防ぐため tuple 化
        actions = tuple(solver.solve(problem))
    except Exception as exc:
        elapsed = perf_counter() - started_at
        return Submission(None, elapsed, f"{type(exc).__name__}: {exc}")

    elapsed = perf_counter() - started_at
    return Submission(actions, elapsed)


def score_submission[ProblemT, ActionT](
    game: GameBase[ProblemT, ActionT],
    problem: ProblemT,
    submission: Submission[ActionT],
) -> MatchResult[ProblemT, ActionT]:
    """指定された盤面で操作列を検証・採点する。"""

    elapsed = submission.elapsed_sec
    if submission.actions is None:
        return MatchResult(problem, "solver_error", elapsed, error=submission.error)

    try:
        score = game.score(problem, submission.actions)
    except ValueError as exc:
        return MatchResult(problem, "invalid_actions", elapsed, error=str(exc))

    return MatchResult(
        problem,
        "ok",
        elapsed,
        score=score,
        actions=submission.actions,
    )


def evaluate_solver[ProblemT, ActionT](
    game: GameBase[ProblemT, ActionT],
    solver: SolverBase[ProblemT, ActionT],
    problem: ProblemT,
) -> MatchResult[ProblemT, ActionT]:
    """指定された問題でソルバーを実行し、時間を計測して採点する。"""
    return score_submission(game, problem, solve_submission(solver, problem))
