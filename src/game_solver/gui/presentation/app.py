"""手動プレイとソルバ再生の起動入口。"""

import sys

import arcade
from pyglet.enums import TextureFilter
from pyglet.font.base import Font

from game_solver.core import MatchResult
from game_solver.game import Action, Problem

from ..logic import SolverReplay
from .interface import FONT_PATH, HEIGHT, WIDTH, WINDOW_SCALE
from .play_views import SolverReplayView
from .title_view import TitleView


def _create_window() -> arcade.Window:
    """共通の設定でウィンドウを作る。"""

    if sys.platform != "emscripten" and FONT_PATH.is_file():
        arcade.load_font(FONT_PATH)

    # 文字のテクスチャを線形補間し、斜線や曲線を滑らかに表示する。
    Font.filters = TextureFilter.LINEAR

    return arcade.Window(
        round(WIDTH * WINDOW_SCALE),
        round(HEIGHT * WINDOW_SCALE),
        "廻路",
        antialiasing=True,
    )


def run_game(seed: int | None = None) -> None:
    """手動プレイをタイトル画面から開始する。"""

    window = _create_window()
    window.show_view(TitleView(seed))
    arcade.run()


def run_visualizer(
    seed: int, result: MatchResult[Problem, Action], *, solver_name: str
) -> None:
    """採点に成功したソルバ結果の自動再生を開始する。"""

    replay = SolverReplay(result, solver_name)

    window = _create_window()
    window.show_view(SolverReplayView(replay, seed))
    arcade.run()
