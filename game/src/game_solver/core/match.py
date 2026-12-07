"""ソルバーの実行時間を計測し、操作列を公式ルールで採点する。"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from time import perf_counter
from typing import Literal

from .game import GameBase
from .solver import SolverBase

type Status = Literal[
    "ok", "timeout", "solver_error", "invalid_actions", "setup_error", "setup_timeout"
]


@dataclass(frozen=True, slots=True)
class ArenaResult:
    """1試合の結果。解答時間を取得できなかった場合は None を返す。"""

    seed: int
    status: Status
    elapsed_sec: float | None = None
    score: int | None = None
    error: str = ""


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
    seed: int,
    submission: Submission[ActionT],
    time_limit: float,
) -> ArenaResult:
    """実測時間を判定し、時間内に返った操作列を公式ルールで採点する。"""

    if not isfinite(time_limit) or time_limit <= 0:
        raise ValueError("Time limit must be positive and finite")

    elapsed = submission.elapsed_sec
    if elapsed > time_limit:
        return ArenaResult(seed, "timeout", elapsed)
    if submission.actions is None:
        return ArenaResult(seed, "solver_error", elapsed, error=submission.error)

    try:
        score = game.score(problem, submission.actions)
    except ValueError as exc:
        return ArenaResult(seed, "invalid_actions", elapsed, error=str(exc))

    return ArenaResult(seed, "ok", elapsed, score=score)


def play_match[ProblemT, ActionT](
    game: GameBase[ProblemT, ActionT],
    solver: SolverBase[ProblemT, ActionT],
    seed: int,
    time_limit: float,
) -> ArenaResult:
    """ソルバーのインスタンスで1試合を行い、解答が返った後に時間を判定する。"""

    if not isfinite(time_limit) or time_limit <= 0:
        raise ValueError("Time limit must be positive and finite")

    problem = game.create_problem(seed)
    submission = solve_submission(solver, problem)

    return score_submission(game, problem, seed, submission, time_limit)
