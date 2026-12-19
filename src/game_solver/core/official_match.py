"""提出ファイルを別プロセスで実行し、1回の公式戦を判定する。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from math import isfinite
from multiprocessing import get_context
from multiprocessing.connection import Connection
from multiprocessing.process import BaseProcess
from pathlib import Path
from threading import Timer
from time import perf_counter
from typing import Literal

from .codec import Codec
from .game import GameBase
from .match import MatchStatus, Submission, score_submission, solve_submission
from .solver import SolverBase, load_solver

type OfficialMatchStatus = (
    MatchStatus | Literal["timeout", "setup_error", "setup_timeout"]
)


@dataclass(frozen=True, slots=True)
class OfficialMatchResult[ProblemT, ActionT]:
    """公式戦の判定と、採点に使用した問題・操作列を保持する。"""

    problem: ProblemT
    status: OfficialMatchStatus
    elapsed_sec: float | None = None
    score: int | None = None
    error: str = ""
    actions: tuple[ActionT, ...] | None = None


def _solver_worker[ProblemT, ActionT](
    path: Path,
    problem: ProblemT,
    solver_type: type[SolverBase[ProblemT, ActionT]],
    action_codec: Codec[ActionT],
    output: Connection,
) -> None:
    """子プロセスで準備完了を通知し、操作列と解答時間を返す。"""

    with output:
        # セットアップ処理（モジュールのロード・ソルバのコンストラクタ実行）
        try:
            solver = load_solver(path, solver_type)
        except Exception as exc:
            output.send_bytes(json.dumps(f"{type(exc).__name__}: {exc}").encode())
            return

        output.send_bytes(b"null")

        # 解答提出処理（ソルバの solve() 実行）
        submission = solve_submission(solver, problem)
        actions = submission.actions
        encoded = None
        encoding_error = None
        try:
            if actions is not None:
                encoded = [action_codec.encode(action) for action in actions]
        except ValueError as exc:
            encoding_error = str(exc)

        output.send_bytes(
            json.dumps(
                (encoded, submission.elapsed_sec, submission.error, encoding_error)
            ).encode()
        )


def _receive(receiver: Connection, worker: BaseProcess, timeout: float) -> bytes:
    """受信全体を待ち、期限までに完了しなければ子プロセスを停止する。"""

    def stop_worker() -> None:
        """受信中のプロセスを停止して、親の読み取りを解除する。"""
        if worker.is_alive():
            worker.kill()

    started_at = perf_counter()
    watchdog = Timer(timeout, stop_worker)
    watchdog.start()

    try:
        message = receiver.recv_bytes()
    except (EOFError, OSError) as exc:
        if perf_counter() - started_at >= timeout:
            raise TimeoutError from exc
        raise
    finally:
        watchdog.cancel()
        watchdog.join()

    # タイマーの実行タイミングが多少遅れた場合でも期限超過を検出できるように
    if perf_counter() - started_at >= timeout:
        raise TimeoutError

    return message


def run_official_match[ProblemT, ActionT](
    game: GameBase[ProblemT, ActionT],
    path: Path,
    seed: int,
    time_limit: float,
    *,
    solver_type: type[SolverBase[ProblemT, ActionT]],
    action_codec: Codec[ActionT],
    setup_limit: float,
    watchdog_grace: float,
) -> OfficialMatchResult[ProblemT, ActionT]:
    """提出を別プロセスで実行し、親プロセスで公式採点する。

    問題は seed から生成し、結果に保持する。採点に成功した操作列も保持する。
    問題と codec は spawn で子プロセスに渡せるよう pickle 可能であること。
    """

    if not isfinite(time_limit) or time_limit <= 0:
        raise ValueError("Time limit must be positive and finite")
    if not isfinite(setup_limit) or setup_limit <= 0:
        raise ValueError("Setup limit must be positive and finite")
    if not isfinite(watchdog_grace) or watchdog_grace < 0:
        raise ValueError("Watchdog grace must be nonnegative and finite")

    problem = game.create_problem(seed)
    context = get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    worker = context.Process(
        target=_solver_worker, args=(path, problem, solver_type, action_codec, sender)
    )

    with receiver, sender:
        setup_started_at = perf_counter()
        worker.start()
        sender.close()

        try:
            # セットアップ処理完了の受信
            try:
                setup_remaining = max(
                    0.0, setup_limit - (perf_counter() - setup_started_at)
                )
                setup_error = json.loads(_receive(receiver, worker, setup_remaining))
            except TimeoutError:
                return OfficialMatchResult(
                    problem, "setup_timeout", error="Solver setup timed out"
                )
            except (EOFError, OSError):
                return OfficialMatchResult(
                    problem, "setup_error", error="Solver exited during setup"
                )

            if setup_error is not None:
                return OfficialMatchResult(problem, "setup_error", error=setup_error)

            # 解答提出の受信
            try:
                actions, elapsed, error, encoding_error = json.loads(
                    _receive(receiver, worker, time_limit + watchdog_grace)
                )
            except TimeoutError:
                return OfficialMatchResult(
                    problem, "timeout", error="Solver watchdog expired"
                )
            except (EOFError, OSError):
                return OfficialMatchResult(
                    problem, "solver_error", error="Solver exited without a result"
                )
        finally:
            if worker.is_alive():
                worker.kill()
            worker.join()
            worker.close()

    if elapsed > time_limit:
        return OfficialMatchResult(problem, "timeout", elapsed)
    if encoding_error is not None:
        return OfficialMatchResult(
            problem, "invalid_actions", elapsed, error=encoding_error
        )

    try:
        decoded = (
            None
            if actions is None
            else tuple(action_codec.decode(action) for action in actions)
        )
    except ValueError as exc:
        return OfficialMatchResult(problem, "invalid_actions", elapsed, error=str(exc))

    result = score_submission(game, problem, Submission(decoded, elapsed, error))
    return OfficialMatchResult(
        problem=result.problem,
        status=result.status,
        elapsed_sec=result.elapsed_sec,
        score=result.score,
        error=result.error,
        actions=result.actions,
    )
