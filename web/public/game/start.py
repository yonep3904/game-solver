"""Pyodide で Arcade の手動プレイを起動する。"""

import asyncio
from array import array

import pyglet
from arcade.gl.backends.webgl.texture import WebGLTexture2D
from pyglet.media.drivers.pyodide_js.adaptation import PyodideJSAudioPlayer

from game_solver.gui.presentation.app import _create_window
from game_solver.gui.presentation.title_view import TitleView


def _fix_audio_end_event() -> None:
    """Pyglet 3.0.dev11 の音声終了イベントを同期的に登録する。"""

    initialize = PyodideJSAudioPlayer.__init__

    def initialize_player(self, driver, source, player):
        """音声プレイヤーの終了コールバックを差し替える。"""

        initialize(self, driver, source, player)

        def on_ended(_event) -> None:
            """再生状態を更新し、音声終了イベントをキューに追加する。"""

            self._playing = False
            pyglet.app.platform_event_loop.post_event(self.player, "on_eos")

        # post_event は同期関数なので asyncio.create_task に渡せない。
        self._source_player.onended = on_ended

    PyodideJSAudioPlayer.__init__ = initialize_player


def _fix_integer_texture_write() -> None:
    """SpriteList の符号なし配列を WebGL の整数テクスチャに合わせる。"""

    # SpriteList の符号なし配列を、INT テクスチャが要求する型で渡す
    write_texture = WebGLTexture2D.write

    def write(self, data, level=0, viewport=None):
        """WebGL の整数テクスチャに合わせて配列の型を変換する。"""

        if self.dtype == "i4" and isinstance(data, (memoryview, array)):
            data = memoryview(data).cast("B").cast("i")
        return write_texture(self, data, level, viewport)

    WebGLTexture2D.write = write


def _fix_timer_scheduling() -> None:
    """Pyodide のイベントループで期限を過ぎたタイマーを補正する。"""

    # Pyodide は処理中に期限を過ぎたタイマーを受け付けない
    loop = asyncio.get_running_loop()
    call_at = loop.call_at

    def schedule_timer(when, callback, *args, context=None):
        """期限を過ぎたタイマーも次のイベントループで実行する。"""

        if when <= loop.time():
            return loop.call_later(0, callback, *args, context=context)
        try:
            return call_at(when, callback, *args, context=context)
        except ValueError:
            if when <= loop.time():
                return loop.call_later(0, callback, *args, context=context)
            raise

    loop.call_at = schedule_timer


def main() -> None:
    """ブラウザー向けの互換処理を適用し、手動プレイを起動する。"""

    _fix_integer_texture_write()
    _fix_audio_end_event()

    window = _create_window()
    window.show_view(TitleView())

    _fix_timer_scheduling()

    # Arcade 4 dev8 の arcade.run() は pyglet に描画間隔 None を渡す
    pyglet.app.run(1 / 60)


main()
