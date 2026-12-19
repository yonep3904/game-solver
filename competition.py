"""運営者向けの提出検証と公式戦の実行を行う。"""

from __future__ import annotations

import sys
from argparse import ArgumentParser, Namespace
from csv import Error as CsvError
from pathlib import Path

from game_solver.core import MatchRecords, iter_matches
from game_solver.core.solver import validate_solver_names
from game_solver.game import Game, Solver
from game_solver.game.codec import WiringActionCodec
from game_solver.game.constants import (
    SOLVER_SETUP_LIMIT_SEC,
    SOLVER_TIME_LIMIT_SEC,
    SOLVER_WATCHDOG_GRACE_SEC,
)


def parse_args(argv: list[str] | None = None) -> Namespace:
    """運営者向けサブコマンドと引数を解析する。"""

    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    validate_parser = commands.add_parser(
        "validate", help="提出モジュールのチーム名を検証"
    )
    validate_parser.add_argument(
        "solvers", nargs="+", type=Path, help="提出された Python ファイル"
    )

    run_parser = commands.add_parser("run", help="公式戦を実行して CSV に記録")
    run_parser.add_argument(
        "solvers", nargs="+", type=Path, help="提出された Python ファイル"
    )
    run_parser.add_argument("-n", type=int, default=30, help="ソルバーあたりのゲーム数")
    run_parser.add_argument("--seed-start", type=int, default=0, help="最初の seed")
    run_parser.add_argument(
        "--csv", required=True, type=Path, help="seed ごとの結果の出力先"
    )

    mode = run_parser.add_mutually_exclusive_group()
    mode.add_argument("--append", action="store_true", help="既存の CSV に結果を追記")
    mode.add_argument(
        "--resume", action="store_true", help="記録済みの試合をスキップして再開"
    )

    args = parser.parse_args(argv)
    if args.command == "run" and args.n <= 0:
        run_parser.error("-n must be positive")

    return args


def validate(args: Namespace) -> int:
    """入力ファイルのチーム名を検証し、対応関係を表示する。"""

    for path, name in validate_solver_names(args.solvers).items():
        print(f"{name}: {path}")

    return 0


def run(args: Namespace) -> int:
    """公式戦を実行し、1試合ごとに CSV に記録する。"""

    names = validate_solver_names(args.solvers)
    seeds = range(args.seed_start, args.seed_start + args.n)
    output: Path = args.csv
    continuing = args.append or args.resume

    if output.exists():
        if not continuing:
            raise ValueError(f"CSV already exists: {output} (use --append or --resume)")
        records = MatchRecords.from_csv(
            output, require_name=True, allow_duplicates=False, group_by="name"
        )
    else:
        records = MatchRecords(
            require_name=True, allow_duplicates=False, group_by="name"
        )

    completed = {(record.name, record.seed) for record in records}
    planned = {(name, seed) for name in names.values() for seed in seeds}
    overlapping = planned.intersection(completed)
    if overlapping and not args.resume:
        matches = ", ".join(f"{name} seed={seed}" for name, seed in sorted(overlapping))
        raise ValueError(f"Matches already recorded: {matches} (use --resume)")

    def should_skip(name: str | None, path: Path, seed: int) -> bool:
        """再開時に記録済みの試合を除外する。"""

        return args.resume and (name, seed) in completed

    # 実行前に出力先を用意し、CSV の書き込み可否も確認する
    MatchRecords().to_csv(output, append=continuing)

    for record in iter_matches(
        Game(),
        names,
        seeds,
        SOLVER_TIME_LIMIT_SEC,
        solver_type=Solver,
        codec=WiringActionCodec(),
        setup_limit=SOLVER_SETUP_LIMIT_SEC,
        watchdog_grace=SOLVER_WATCHDOG_GRACE_SEC,
        should_skip=should_skip,
    ):
        # 1試合ずつ追記してファイルを閉じ、中断後にも記録を利用できるようにする
        batch = MatchRecords(
            [record], require_name=True, allow_duplicates=False, group_by="name"
        )
        batch.to_csv(output, append=True)
        records.append(record)
        print(
            f"{record.name} seed={record.seed}: {record.status} {record.error}".rstrip(),
            flush=True,
        )

    for summary in records.summarize():
        print(summary)

    return int(any(record.status != "ok" for record in records))


def main(argv: list[str] | None = None) -> int:
    """指定したサブコマンドを実行し、終了コードを返す。"""

    args = parse_args(argv)
    try:
        if args.command == "validate":
            return validate(args)
        return run(args)
    except (OSError, ValueError, CsvError) as exc:
        print(exc, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
