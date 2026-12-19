"""複数の提出ソルバーを同じ seed 群で採点する。"""

from __future__ import annotations

import sys
from argparse import ArgumentParser, Namespace
from csv import Error as CsvError
from math import isfinite
from pathlib import Path

from game_solver.core import MatchRecords, run_arena
from game_solver.game import Game, Solver
from game_solver.game.codec import WiringActionCodec
from game_solver.game.constants import (
    RANKING_SEED,
    SOLVER_SETUP_LIMIT_SEC,
    SOLVER_TIME_LIMIT_SEC,
    SOLVER_WATCHDOG_GRACE_SEC,
)
from game_solver.game.ranking import rank_solvers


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
    parser.add_argument("--append", action="store_true", help="既存の CSV に結果を追記")

    args = parser.parse_args(argv)
    if args.n <= 0:
        parser.error("-n must be positive")
    if not isfinite(args.time_limit) or args.time_limit <= 0:
        parser.error("--time-limit must be positive and finite")

    if args.append and args.csv is None:
        parser.error("--append requires --csv")

    return args


def run(
    solvers: list[Path],
    n: int,
    seed_start: int,
    time_limit: float,
    *,
    csv_path: Path | None,
    append: bool,
) -> int:
    """対戦を実行し、統計と順位を出力する。"""

    if csv_path is not None and csv_path.exists():
        if not append:
            raise ValueError(f"CSV already exists: {csv_path} (use --append)")
        # 追記先の形式を対戦開始前に確認する
        MatchRecords.from_csv(csv_path)

    # 1ファイルを1候補として扱い、同一ファイルの重複指定をまとめる。
    paths = list(dict.fromkeys(path.resolve() for path in solvers))
    seeds = range(seed_start, seed_start + n)
    result = run_arena(
        Game(),
        paths,
        seeds,
        time_limit,
        solver_type=Solver,
        action_codec=WiringActionCodec(),
        setup_limit=SOLVER_SETUP_LIMIT_SEC,
        watchdog_grace=SOLVER_WATCHDOG_GRACE_SEC,
    )

    for record in result:
        if record.status != "ok":
            print(
                f"{record.path} seed={record.seed}: {record.status} {record.error}".rstrip()
            )

    for summary in result.summarize():
        print(summary)

    print(f"順位 (抽選 seed={RANKING_SEED})")
    for ranked in rank_solvers(result, expected_solvers=paths, expected_seeds=seeds):
        print(ranked)

    if csv_path is not None:
        result.to_csv(csv_path, append=append)

    return int(any(record.status != "ok" for record in result))


def main(args: Namespace) -> int:
    """参加者向け対戦を実行し、終了コードを返す。"""

    try:
        return run(
            args.solvers,
            args.n,
            args.seed_start,
            args.time_limit,
            csv_path=args.csv,
            append=args.append,
        )
    except (OSError, ValueError, CsvError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(parse_args()))
