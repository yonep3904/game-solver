"""配線ゲームとソルバ再生の Arcade 版を起動する。"""

import sys
from argparse import ArgumentParser, Namespace
from pathlib import Path

from game_solver.gui import BoardSettings, solve


def parse_args(argv: list[str] | None = None) -> Namespace:
    """seed と、自動再生するソルバの指定を解析する。"""

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int)
    parser.add_argument(
        "--solver", type=Path, help="自動再生するソルバの Python ファイル"
    )

    return parser.parse_args(argv)


def main(args: Namespace) -> int:
    """指定に応じて手動プレイかソルバ再生を開始する。"""

    from game_solver.gui.presentation import run_game, run_visualizer

    if args.solver is None:
        run_game(args.seed)
        return 0

    seed = 0 if args.seed is None else args.seed
    try:
        result = solve(args.solver, BoardSettings(seed).create_problem())
        run_visualizer(seed, result, solver_name=args.solver.name)
    except ValueError as exc:
        print(f"play_gui.py: error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(parse_args()))
