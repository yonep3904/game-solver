"""ソルバの操作列を盤面上で自動再生する。"""

import sys
from argparse import ArgumentParser, Namespace
from pathlib import Path

from game_solver.game.constants import BOARD_HEIGHT, BOARD_WIDTH, TURN_LIMIT
from game_solver.gui import BoardSettings, solve


def parse_args(argv: list[str] | None = None) -> Namespace:
    """ソルバのファイル名と盤面設定を解析する。"""

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("solver", type=Path, help="ソルバの Python ファイル")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--width", type=int, default=BOARD_WIDTH)
    parser.add_argument("--height", type=int, default=BOARD_HEIGHT)
    parser.add_argument("--turns", type=int, default=TURN_LIMIT)

    return parser.parse_args(argv)


def main(args: Namespace) -> int:
    """指定盤面でソルバを実行し、結果を自動再生する。"""

    try:
        problem = BoardSettings(
            args.seed, args.width, args.height, args.turns
        ).create_problem()
        result = solve(args.solver, problem)

        from game_solver.gui.presentation import run_visualizer

        run_visualizer(args.seed, result, solver_name=args.solver.name)
    except ValueError as exc:
        print(f"visualize_solver.py: error: {exc}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main(parse_args()))
