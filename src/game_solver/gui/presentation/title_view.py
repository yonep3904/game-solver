"""seed 入力とタイトル画面。"""

from itertools import pairwise
from secrets import randbits
from typing import Final

import arcade
from arcade import Sprite, SpriteList

from ..logic import BoardSettings, ManualPlay
from .interface import (
    ACCENT_COLOR,
    BORDER_COLOR,
    EFFECT_TEXTURE_COLOR,
    INACTIVE_COLOR,
    MUTED_TEXT_COLOR,
    PANEL_COLOR,
    POWERED_COLOR,
    TITLE_CIRCUIT_GLOW_COLOR,
    TITLE_CIRCUIT_TRACE_COLOR,
    WARNING_COLOR,
    Labels,
    add_button,
    backdrop,
    create_ui_manager,
    draw_shortcut,
)
from .play_views import ManualGameView

# seed の生成範囲と入力欄の最大文字数
_RANDOM_SEED_BITS: Final = 32
_SEED_INPUT_LIMIT: Final = 22

# 開始ボタンと入力欄の位置・大きさ
_START_BUTTON_AREA: Final = arcade.LBWH(74, 181, 333, 52)
_SEED_FIELD: Final = arcade.LBWH(74, 253, 333, 46)

# タイトル、説明、入力欄に添えるラベルの座標と文字サイズ
_TITLE_FIRST_LINE: Final = (70, 548, 83)
_TITLE_SECOND_LINE: Final = (70, 450, 72)
_DESCRIPTION_LABEL: Final = (74, 374, 17)
_SEED_HEADING: Final = (75, 317, 12)
_SEED_LABEL: Final = (88, 276, 14)
_ERROR_LABEL: Final = (75, 147, 13)
_START_SHORTCUT_POSITION: Final = (207, 22)

# 回路図を流れる光のスプライト
_TITLE_HALO_TEXTURE_SIZE: Final = 128
_TITLE_HALO_SCALE: Final = 1.8
_TITLE_HALO_ALPHA: Final = 130

# 回路図の主経路と分岐を構成する画面座標
_CIRCUIT_PATH: Final = ((619, 174), (619, 369), (783, 369), (783, 530), (999, 530))
_CIRCUIT_BRANCH_ENDS: Final = ((961, 244), (783, 218))
_CIRCUIT_BRANCHES: Final = (
    (783, 369, 961, 369),
    (961, 369, *_CIRCUIT_BRANCH_ENDS[0]),
    (783, 369, *_CIRCUIT_BRANCH_ENDS[1]),
)

# 回路図の線幅・配色と、光が移動する速さ
_CIRCUIT_GLOW_WIDTH: Final = 18
_CIRCUIT_TRACE_WIDTH: Final = 3
_CIRCUIT_NODE_RADIUS: Final = 12
_CIRCUIT_NODE_STROKE: Final = 2
_CIRCUIT_EDGES_PER_SECOND: Final = 1.25
_CIRCUIT_FADE_IN_SECONDS: Final = 0.25
_CIRCUIT_FADE_OUT_SECONDS: Final = 0.80
_CIRCUIT_PAUSE_SECONDS: Final = 0.25
_CIRCUIT_HEAD_RADIUS: Final = 4
_CIRCUIT_HEAD_ALPHA: Final = 255


def _circuit_light(elapsed: float) -> tuple[tuple[float, float], float] | None:
    """周回中の光の座標と半径・明るさの倍率を返す。消灯中は None。"""

    edge_count = len(_CIRCUIT_PATH) - 1
    travel_seconds = edge_count / _CIRCUIT_EDGES_PER_SECOND
    cycle_seconds = (
        _CIRCUIT_FADE_IN_SECONDS
        + travel_seconds
        + _CIRCUIT_FADE_OUT_SECONDS
        + _CIRCUIT_PAUSE_SECONDS
    )
    elapsed %= cycle_seconds

    # 始点で光を短時間だけ広げ、通常の大きさに達してから移動する
    if elapsed < _CIRCUIT_FADE_IN_SECONDS:
        return _CIRCUIT_PATH[0], elapsed / _CIRCUIT_FADE_IN_SECONDS

    elapsed -= _CIRCUIT_FADE_IN_SECONDS

    # 終点に到達したら光を収縮させ、その後に短い消灯時間を設ける
    if elapsed >= travel_seconds:
        fading = elapsed - travel_seconds
        if fading >= _CIRCUIT_FADE_OUT_SECONDS:
            return None
        return _CIRCUIT_PATH[-1], 1 - fading / _CIRCUIT_FADE_OUT_SECONDS

    # 移動中は経過時間を辺番号と辺内の進捗に分け、光の位置を補間する
    progress = elapsed * _CIRCUIT_EDGES_PER_SECOND
    index = min(int(progress), edge_count - 1)
    part = progress - index
    x1, y1 = _CIRCUIT_PATH[index]
    x2, y2 = _CIRCUIT_PATH[index + 1]
    return (x1 + (x2 - x1) * part, y1 + (y2 - y1) * part), 1.0


class TitleView(arcade.View):
    """seed を入力し、Arcade のプレイ画面へ切り替える。"""

    def __init__(self, seed: int | None = None) -> None:
        """seed 入力欄の初期値、開始ボタン、背景演出を用意する。"""

        super().__init__()
        self.seed = "" if seed is None else str(seed)
        self.error = ""
        self.labels = Labels()
        self.elapsed = 0.0
        self.ui = create_ui_manager()

        add_button(
            self.ui,
            _START_BUTTON_AREA,
            "Begin shift",
            self._start,
            primary=True,
        )

        self._halo_list: SpriteList[Sprite] = SpriteList()
        self._halo = Sprite(
            arcade.make_soft_circle_texture(
                _TITLE_HALO_TEXTURE_SIZE, EFFECT_TEXTURE_COLOR
            ),
            scale=_TITLE_HALO_SCALE,
        )
        self._halo.color = POWERED_COLOR
        self._halo.alpha = _TITLE_HALO_ALPHA
        self._halo_list.append(self._halo)

    def _start(self) -> None:
        """入力された seed で盤面を作り、手動プレイ画面を開く。"""

        try:
            seed = (
                int(self.seed.strip())
                if self.seed.strip()
                else randbits(_RANDOM_SEED_BITS)
            )
            problem = BoardSettings(seed).create_problem()
        except ValueError:
            self.error = "Enter an integer seed or leave the field empty."
            return

        # タイトルへ戻る際も、実際に使った seed を入力欄に残す
        self.window.show_view(
            ManualGameView(
                ManualPlay(problem),
                seed,
                lambda: self.window.show_view(TitleView(seed)),
            )
        )

    def on_update(self, delta_time: float) -> None:
        """タイトルの配線に沿って光を移動させる。"""

        self.elapsed += delta_time

    def on_show_view(self) -> None:
        """タイトルのボタンで入力を受け付ける。"""

        self.ui.enable()

    def on_hide_view(self) -> None:
        """画面を切り替えるときにボタンの入力受付を解除する。"""

        self.ui.disable()

    def on_text(self, text: str) -> None:
        """seed 欄に数字または先頭の負号を入力する。"""

        if len(self.seed) < _SEED_INPUT_LIMIT and (
            text.isdecimal() or (not self.seed and text == "-")
        ):
            self.seed += text
            self.error = ""

    def on_key_press(self, symbol: int, modifiers: int) -> None:
        """seed の削除やゲーム開始を処理する。"""

        if symbol == arcade.key.ENTER:
            self._start()
        elif symbol == arcade.key.BACKSPACE:
            self.seed = self.seed[:-1]
            self.error = ""
        elif symbol == arcade.key.ESCAPE:
            self.window.close()

    def on_draw(self) -> None:
        """タイトル、seed 欄、動く回路図を描く。"""

        self.clear()
        self.ui.camera.use()
        backdrop()

        draw = self.labels.draw
        draw("title_a", "GRID", *_TITLE_FIRST_LINE, bold=True)
        draw("title_b", "RESTORE", *_TITLE_SECOND_LINE, ACCENT_COLOR, bold=True)
        draw(
            "purpose",
            "Rotate the wires. Bring the city back online.",
            *_DESCRIPTION_LABEL,
            MUTED_TEXT_COLOR,
        )

        # 入力欄の枠、現在の入力値、入力エラーを描く
        draw("seed_label", "BOARD SEED", *_SEED_HEADING, MUTED_TEXT_COLOR, mono=True)

        field = _SEED_FIELD
        arcade.draw_rect_filled(field, PANEL_COLOR)
        arcade.draw_rect_outline(field, BORDER_COLOR)
        draw("seed", self.seed or "Random if empty", *_SEED_LABEL, mono=True)

        if self.error:
            draw("error", self.error, *_ERROR_LABEL, WARNING_COLOR)

        self._draw_circuit()
        draw_shortcut(
            self.labels, "start", "Begin shift", "Enter", *_START_SHORTCUT_POSITION
        )
        self.ui.draw()

    def _draw_circuit(self) -> None:
        """装飾用の回路図と、主経路に沿って周回する光を描く。"""

        nodes = _CIRCUIT_PATH
        for (x1, y1), (x2, y2) in pairwise(nodes):
            arcade.draw_line(
                x1, y1, x2, y2, TITLE_CIRCUIT_GLOW_COLOR, _CIRCUIT_GLOW_WIDTH
            )
            arcade.draw_line(
                x1, y1, x2, y2, TITLE_CIRCUIT_TRACE_COLOR, _CIRCUIT_TRACE_WIDTH
            )

        for x1, y1, x2, y2 in _CIRCUIT_BRANCHES:
            arcade.draw_line(x1, y1, x2, y2, INACTIVE_COLOR, _CIRCUIT_TRACE_WIDTH)

        # 主経路の節と分岐の端点に丸い接点を描く
        for x, y in (*nodes, *_CIRCUIT_BRANCH_ENDS):
            arcade.draw_circle_filled(x, y, _CIRCUIT_NODE_RADIUS, PANEL_COLOR)
            arcade.draw_circle_outline(
                x,
                y,
                _CIRCUIT_NODE_RADIUS,
                POWERED_COLOR if (x, y) in nodes else INACTIVE_COLOR,
                _CIRCUIT_NODE_STROKE,
            )

        # 消灯時間には光を描かず、半径と明るさを同じ割合で変える
        light = _circuit_light(self.elapsed)
        if light is None:
            return

        position, scale = light
        if scale <= 0:
            return

        self._halo.position = position
        self._halo.scale = _TITLE_HALO_SCALE * scale
        self._halo.alpha = round(_TITLE_HALO_ALPHA * scale)

        ctx = self.window.ctx
        self._halo_list.draw(blend_function=(ctx.SRC_ALPHA, ctx.ONE))
        arcade.draw_circle_filled(
            *position,
            _CIRCUIT_HEAD_RADIUS * scale,
            (*POWERED_COLOR, round(_CIRCUIT_HEAD_ALPHA * scale)),
        )
