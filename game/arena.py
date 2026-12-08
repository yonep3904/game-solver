"""複数の提出ソルバーを同じ seed 群で採点する。"""

from __future__ import annotations

from argparse import ArgumentParser, Namespace
from math import isfinite
from pathlib import Path

from game_solver.core.arena import run_arena, summarize_results, write_results_csv
from game_solver.game import Game, Solver
from game_solver.game.codec import WiringActionCodec
from game_solver.game.constants import (
    SOLVER_SETUP_LIMIT_SEC,
    SOLVER_TIME_LIMIT_SEC,
    SOLVER_WATCHDOG_GRACE_SEC,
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
        rows = list(
            run_arena(
                Game(),
                args.solvers,
                seeds,
                args.time_limit,
                solver_type=Solver,
                codec=WiringActionCodec(),
                setup_limit=SOLVER_SETUP_LIMIT_SEC,
                watchdog_grace=SOLVER_WATCHDOG_GRACE_SEC,
            )
        )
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
