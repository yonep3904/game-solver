"""Pyodide で Arcade の手動プレイを起動する。"""

import asyncio
from array import array

import pyglet
from arcade.gl.backends.webgl.texture import WebGLTexture2D  # type: ignore

from game_solver.gui.presentation.app import _create_window
from game_solver.gui.presentation.title_view import TitleView


def main() -> None:
    """ブラウザー用のイベントループを起動する。"""

    # SpriteList の符号なし配列を、INT テクスチャが要求する型で渡す
    write_texture = WebGLTexture2D.write

    def write(self, data, level=0, viewport=None):
        if self.dtype == "i4" and isinstance(data, (memoryview, array)):
            data = memoryview(data).cast("B").cast("i")
        return write_texture(self, data, level, viewport)

    WebGLTexture2D.write = write

    window = _create_window()
    window.show_view(TitleView())

    # Pyodide は処理中に期限を過ぎたタイマーを受け付けない
    loop = asyncio.get_running_loop()
    call_at = loop.call_at

    def schedule_timer(when, callback, *args, context=None):
        if when <= loop.time():
            return loop.call_later(0, callback, *args, context=context)
        try:
            return call_at(when, callback, *args, context=context)
        except ValueError:
            if when <= loop.time():
                return loop.call_later(0, callback, *args, context=context)
            raise

    loop.call_at = schedule_timer
    # Arcade 4 dev8 の arcade.run() は pyglet に描画間隔 None を渡す
    pyglet.app.run(1 / 60)


main()
