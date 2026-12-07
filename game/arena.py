"""複数の提出ソルバーを同じ seed 群で採点する。"""

from __future__ import annotations

import csv
import importlib.util
import json
import sys
from argparse import ArgumentParser, Namespace
from collections.abc import Iterable, Sequence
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

from game_solver.core.match import (
    ArenaResult,
    Submission,
    score_submission,
    solve_submission,
)
from game_solver.game import Action, Game, Problem, Rotate, Solver, Wait
from game_solver.game.constants import (
    SOLVER_SETUP_LIMIT_SEC,
    SOLVER_TIME_LIMIT_SEC,
    SOLVER_WATCHDOG_GRACE_SEC,
)

type ActionData = list[str | int]


def _load_solver(path: Path) -> Solver:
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
        and issubclass(candidate, Solver)
        and not isabstract(candidate)
    }

    if len(classes) != 1:
        raise ValueError("Define exactly one concrete Solver class")

    return classes.pop()()


def _encode_actions(actions: Sequence[Action]) -> tuple[ActionData | None, ...]:
    """公式の操作を転送用に変換し、未対応の操作は None で表す。"""

    encoded: list[ActionData | None] = []
    for action in actions:
        if type(action) is Wait:
            encoded.append(["wait"])
        elif type(action) is Rotate and all(
            type(value) is int for value in (action.x, action.y, action.orientation)
        ):
            encoded.append(["rotate", action.x, action.y, action.orientation])
        else:
            encoded.append(None)

    return tuple(encoded)


def _decode_actions(actions: Sequence[ActionData | None]) -> tuple[Action, ...]:
    """受け取った操作を公式の型に戻す。"""

    decoded: list[Action] = []
    for action in actions:
        match action:
            case ["wait"]:
                decoded.append(Wait())
            case ["rotate", int(x), int(y), int(orientation)]:
                decoded.append(Rotate(x, y, orientation))
            case _:
                raise ValueError("The solver returned an unsupported action")

    return tuple(decoded)


def _solver_worker(path: Path, problem: Problem, output: Connection) -> None:
    """子プロセスで準備完了を通知し、操作列と解答時間を返す。"""

    with output:
        # セットアップ処理（モジュールのロード・ソルバのコンストラクタ実行）
        try:
            solver = _load_solver(path)
        except Exception as exc:
            output.send_bytes(json.dumps(f"{type(exc).__name__}: {exc}").encode())
            return

        output.send_bytes(b"null")

        # 解答提出処理（ソルバの solve() 実行）
        submission = solve_submission(solver, problem)
        actions = submission.actions
        encoded = _encode_actions(actions) if actions is not None else None
        output.send_bytes(
            json.dumps((encoded, submission.elapsed_sec, submission.error)).encode()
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


def play_solver_file(
    game: Game, path: Path, seed: int, time_limit: float
) -> ArenaResult:
    """提出を別プロセスで実行し、親プロセスで公式採点する。"""

    if not isfinite(time_limit) or time_limit <= 0:
        raise ValueError("Time limit must be positive and finite")

    problem = game.create_problem(seed)
    context = get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    worker = context.Process(target=_solver_worker, args=(path, problem, sender))

    with receiver, sender:
        setup_started_at = perf_counter()
        worker.start()
        sender.close()

        try:
            # セットアップ処理完了の受信
            try:
                setup_remaining = max(
                    0.0, SOLVER_SETUP_LIMIT_SEC - (perf_counter() - setup_started_at)
                )
                setup_error = json.loads(_receive(receiver, worker, setup_remaining))
            except TimeoutError:
                return ArenaResult(
                    seed, "setup_timeout", error="Solver setup timed out"
                )
            except (EOFError, OSError):
                return ArenaResult(
                    seed, "setup_error", error="Solver exited during setup"
                )

            if setup_error is not None:
                return ArenaResult(seed, "setup_error", error=setup_error)

            # 解答提出の受信
            try:
                actions, elapsed, error = json.loads(
                    _receive(receiver, worker, time_limit + SOLVER_WATCHDOG_GRACE_SEC)
                )
            except TimeoutError:
                return ArenaResult(seed, "timeout", error="Solver watchdog expired")
            except (EOFError, OSError):
                return ArenaResult(
                    seed, "solver_error", error="Solver exited without a result"
                )
        finally:
            if worker.is_alive():
                worker.kill()
            worker.join()
            worker.close()

    try:
        decoded = (
            _decode_actions(actions)
            if elapsed <= time_limit and actions is not None
            else None
        )
    except ValueError as exc:
        return ArenaResult(seed, "invalid_actions", elapsed, error=str(exc))

    return score_submission(
        game, problem, seed, Submission(decoded, elapsed, error), time_limit
    )


def run_arena(
    game: Game, paths: Iterable[Path], seeds: Iterable[int], time_limit: float
) -> Iterable[tuple[Path, ArenaResult]]:
    """各提出ファイルを同じ seed 群で採点する。"""

    shared_seeds = tuple(seeds)

    for path in paths:
        resolved = path.resolve()
        for seed in shared_seeds:
            yield resolved, play_solver_file(game, resolved, seed, time_limit)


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


def summarize_results(
    rows: Iterable[tuple[Path, ArenaResult]],
) -> list[SolverSummary]:
    """ファイルごとに、取得できた時間と成功時の得点を集計する。"""

    by_solver: dict[Path, list[ArenaResult]] = {}
    for path, result in rows:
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


def write_results_csv(path: Path, rows: Iterable[tuple[Path, ArenaResult]]) -> None:
    """seed ごとの対戦結果を CSV に書き出す。"""

    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.writer(output)
        writer.writerow(("solver", "seed", "status", "elapsed_sec", "score", "error"))
        writer.writerows(
            (solver, row.seed, row.status, row.elapsed_sec, row.score, row.error)
            for solver, row in rows
        )


def parse_args(argv: list[str] | None = None) -> Namespace:
    """ソルバーファイル、seed、時間枠、出力先を解析する。"""

    parser = ArgumentParser(description=__doc__)

    parser.add_argument(
        "solvers", nargs="+", type=Path, help="ソルバーの Python ファイル"
    )
    parser.add_argument("-n", type=int, default=30, help="ソルバーあたりのゲーム数")
    parser.add_argument("--seed-start", type=int, default=0, help="最初の seed")
    parser.add_argument(
        "--time-limit",
        type=float,
        default=SOLVER_TIME_LIMIT_SEC,
        help="1ゲームのソルバー時間枠 (秒)",
    )
    parser.add_argument("--csv", type=Path, help="seed ごとの結果の出力先")

    args = parser.parse_args(argv)
    if args.n <= 0:
        parser.error("-n must be positive")
    if not isfinite(args.time_limit) or args.time_limit <= 0:
        parser.error("--time-limit must be positive and finite")

    return args


def run(args: Namespace) -> int:
    """対戦を実行し、成功したゲームの統計と失敗件数を出力する。"""

    seeds = range(args.seed_start, args.seed_start + args.n)
    try:
        rows = list(run_arena(Game(), args.solvers, seeds, args.time_limit))
    except NotImplementedError:
        # TODO: エンジン実装が終わったら消す
        print("公式エンジンの問題生成または採点が未実装です。")
        return 1

    for path, row in rows:
        if row.status != "ok":
            print(f"{path} seed={row.seed}: {row.status} {row.error}".rstrip())

    for summary in summarize_results(rows):
        print(summary)

    if args.csv is not None:
        write_results_csv(args.csv, rows)

    return int(any(row.status != "ok" for _, row in rows))


if __name__ == "__main__":
    raise SystemExit(run(parse_args()))
