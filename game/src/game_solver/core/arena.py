"""提出ファイルを別プロセスで実行し、同じ seed 群で採点する。"""

from __future__ import annotations

import csv
import importlib.util
import json
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from inspect import isabstract
from math import isfinite
from multiprocessing import get_context
from multiprocessing.connection import Connection
from multiprocessing.process import BaseProcess
from pathlib import Path
from statistics import mean, median
from threading import Timer
from time import perf_counter

from .codec import ActionCodec
from .game import GameBase
from .match import (
    MatchResult,
    Submission,
    score_submission,
    solve_submission,
)
from .solver import SolverBase


def _load_solver[ProblemT, ActionT](
    path: Path, solver_type: type[SolverBase[ProblemT, ActionT]]
) -> SolverBase[ProblemT, ActionT]:
    """提出ファイルから、引数なしで生成できる具象ソルバーを一つ読み込む。"""

    spec = importlib.util.spec_from_file_location("_arena_submission", path)
    if spec is None or spec.loader is None:
        raise ValueError(f"Cannot load solver file: {path}")

    module = importlib.util.module_from_spec(spec)
    # 提出モジュールはこの子プロセスの終了まで利用できる。
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    # 以下の条件を満たすオブジェクトを抽出する
    # 1. クラスであること
    # 2. 指定したモジュール内に直接定義されていること
    # 3. Solver クラスを継承していること
    # 4. 抽象クラスではないこと
    classes = {
        candidate
        for candidate in vars(module).values()
        if isinstance(candidate, type)
        and candidate.__module__ == spec.name
        and issubclass(candidate, solver_type)
        and not isabstract(candidate)
    }

    if len(classes) != 1:
        raise ValueError("Define exactly one concrete Solver class")

    return classes.pop()()


def _solver_worker[ProblemT, ActionT](
    path: Path,
    problem: ProblemT,
    solver_type: type[SolverBase[ProblemT, ActionT]],
    codec: ActionCodec[ActionT],
    output: Connection,
) -> None:
    """子プロセスで準備完了を通知し、操作列と解答時間を返す。"""

    with output:
        # セットアップ処理（モジュールのロード・ソルバのコンストラクタ実行）
        try:
            solver = _load_solver(path, solver_type)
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
                encoded = [codec.encode(action) for action in actions]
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


def run_match[ProblemT, ActionT](
    game: GameBase[ProblemT, ActionT],
    path: Path,
    seed: int,
    time_limit: float,
    *,
    solver_type: type[SolverBase[ProblemT, ActionT]],
    codec: ActionCodec[ActionT],
    setup_limit: float,
    watchdog_grace: float,
) -> MatchResult:
    """提出を別プロセスで実行し、親プロセスで公式採点する。

    codec と問題は spawn で子プロセスに渡せるよう、pickle 可能であること。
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
        target=_solver_worker, args=(path, problem, solver_type, codec, sender)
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
                return MatchResult(
                    seed, "setup_timeout", error="Solver setup timed out"
                )
            except (EOFError, OSError):
                return MatchResult(
                    seed, "setup_error", error="Solver exited during setup"
                )

            if setup_error is not None:
                return MatchResult(seed, "setup_error", error=setup_error)

            # 解答提出の受信
            try:
                actions, elapsed, error, encoding_error = json.loads(
                    _receive(receiver, worker, time_limit + watchdog_grace)
                )
            except TimeoutError:
                return MatchResult(seed, "timeout", error="Solver watchdog expired")
            except (EOFError, OSError):
                return MatchResult(
                    seed, "solver_error", error="Solver exited without a result"
                )
        finally:
            if worker.is_alive():
                worker.kill()
            worker.join()
            worker.close()

    decoded = None
    if elapsed <= time_limit:
        if encoding_error is not None:
            return MatchResult(seed, "invalid_actions", elapsed, error=encoding_error)
        if actions is not None:
            try:
                decoded = tuple(codec.decode(action) for action in actions)
            except ValueError as exc:
                return MatchResult(seed, "invalid_actions", elapsed, error=str(exc))

    return score_submission(
        game, problem, seed, Submission(decoded, elapsed, error), time_limit
    )


def run_arena[ProblemT, ActionT](
    game: GameBase[ProblemT, ActionT],
    paths: Iterable[Path],
    seeds: Iterable[int],
    time_limit: float,
    *,
    solver_type: type[SolverBase[ProblemT, ActionT]],
    codec: ActionCodec[ActionT],
    setup_limit: float,
    watchdog_grace: float,
) -> ArenaResult:
    """各提出ファイルを同じ seed 群で採点する。"""

    shared_seeds = tuple(seeds)
    rows: list[tuple[Path, MatchResult]] = []
    for path in paths:
        resolved = path.resolve()
        for seed in shared_seeds:
            result = run_match(
                game,
                resolved,
                seed,
                time_limit,
                solver_type=solver_type,
                codec=codec,
                setup_limit=setup_limit,
                watchdog_grace=watchdog_grace,
            )
            rows.append((resolved, result))

    return ArenaResult(tuple(rows))


@dataclass(frozen=True, slots=True)
class SolverSummary:
    """提出ファイルごとの対戦統計。"""

    path: Path
    successful_games: int
    total_games: int
    mean_elapsed_sec: float | None
    mean_score: float | None
    median_score: float | None
    min_score: int | None
    max_score: int | None

    def __str__(self) -> str:
        """対戦統計を端末表示用の1行に整形する。"""

        summary = f"{self.path} 成功 {self.successful_games}/{self.total_games}"
        if self.mean_elapsed_sec is not None:
            summary += f" 平均解答時間 {self.mean_elapsed_sec:.3f} 秒"
        if self.mean_score is not None:
            summary += (
                f" 平均得点 {self.mean_score:.2f} 中央値 {self.median_score:.2f}"
                f" 最低 {self.min_score} 最高 {self.max_score}"
            )

        return summary


@dataclass(frozen=True, slots=True)
class ArenaResult:
    """提出ファイルと seed ごとの試合結果を実行順に保持する。"""

    rows: tuple[tuple[Path, MatchResult], ...]

    def summarize_results(self) -> list[SolverSummary]:
        """ファイルごとに、取得できた時間と成功時の得点を集計する。"""

        by_solver: dict[Path, list[MatchResult]] = {}
        for path, result in self.rows:
            by_solver.setdefault(path, []).append(result)

        summaries: list[SolverSummary] = []
        for path, results in by_solver.items():
            scores = [row.score for row in results if row.score is not None]
            times = [row.elapsed_sec for row in results if row.elapsed_sec is not None]
            summaries.append(
                SolverSummary(
                    path=path,
                    successful_games=len(scores),
                    total_games=len(results),
                    mean_elapsed_sec=mean(times) if times else None,
                    mean_score=mean(scores) if scores else None,
                    median_score=median(scores) if scores else None,
                    min_score=min(scores) if scores else None,
                    max_score=max(scores) if scores else None,
                )
            )
        return summaries

    def write_results_csv(self, path: Path) -> None:
        """seed ごとの対戦結果を CSV に書き出す。"""

        with path.open("w", newline="", encoding="utf-8") as output:
            writer = csv.writer(output)
            writer.writerow(
                ("solver", "seed", "status", "elapsed_sec", "score", "error")
            )
            writer.writerows(
                (solver, row.seed, row.status, row.elapsed_sec, row.score, row.error)
                for solver, row in self.rows
            )
