"""配線ゲームとソルバ再生の Arcade 版を起動する。"""

import io
import sys
import warnings
from argparse import ArgumentParser, Namespace
from contextlib import redirect_stdout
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

    # GUI ライブラリの既知の警告を抑制する
    stdout = io.StringIO()

    with warnings.catch_warnings(), redirect_stdout(stdout):
        warnings.filterwarnings(
            "ignore",
            message=r"FFmpeg release version not found\.",
            category=UserWarning,
            module=r"pyglet\.media\.codecs",
        )

        from game_solver.gui import (
            run_game,
            run_visualizer,
        )

    # PyMunk に関する警告以外の標準出力は維持する
    for line in stdout.getvalue().splitlines(keepends=True):
        if not line.startswith("WARNING: Running without PyMunk."):
            print(line, end="")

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
