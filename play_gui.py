"""配線ゲームとソルバ再生の Arcade 版を起動する。"""

import io
import sys
import warnings
from argparse import ArgumentParser, Namespace
from collections.abc import Generator
from contextlib import contextmanager, redirect_stdout
from pathlib import Path


def parse_args(argv: list[str] | None = None) -> Namespace:
    """seed と、自動再生するソルバの指定を解析する。"""

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int)
    parser.add_argument(
        "--solver", type=Path, help="自動再生するソルバの Python ファイル"
    )

    return parser.parse_args(argv)


@contextmanager
def _quiet_gui_import() -> Generator[None]:
    """GUI ライブラリのインポート時に既知の警告を抑制する。"""

    # PyGlet の FFmpeg 警告を抑制する
    stdout = io.StringIO()
    with warnings.catch_warnings(), redirect_stdout(stdout):
        warnings.filterwarnings(
            "ignore",
            message=r"FFmpeg release version not found\.",
            category=UserWarning,
            module=r"pyglet\.media\.codecs",
        )
        yield

    # PyMunk に関する警告以外の標準出力は維持する
    for line in stdout.getvalue().splitlines(keepends=True):
        if not line.startswith("WARNING: Running without PyMunk."):
            print(line, end="")


def play(seed: int | None) -> int:
    """GUI で手動プレイを開始する。"""

    with _quiet_gui_import():
        from game_solver.gui import run_game

    run_game(seed)
    return 0


def visualize(path: Path, seed: int | None) -> int:
    """指定されたソルバの操作列を GUI で再生する。"""

    with _quiet_gui_import():
        from game_solver.gui import BoardSettings, run_visualizer, solve

    seed = 0 if seed is None else seed
    try:
        result = solve(path, BoardSettings(seed).create_problem())
        run_visualizer(seed, result, solver_name=path.name)
    except ValueError as exc:
        print(f"play_gui.py: error: {exc}", file=sys.stderr)
        return 2

    return 0


def main(args: Namespace) -> int:
    """指定に応じて手動プレイかソルバ再生を開始する。"""

    if args.solver is None:
        return play(args.seed)

    return visualize(args.solver, args.seed)


if __name__ == "__main__":
    raise SystemExit(main(parse_args()))
