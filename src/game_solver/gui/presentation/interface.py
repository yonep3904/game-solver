"""Arcade の画面レイアウトと共通部品。"""

from collections.abc import Callable
from typing import Final, Literal

import arcade
from arcade.gui import UIFlatButton, UIManager, UIOnClickEvent

# レイアウト座標を固定し、表示時にウィンドウ全体を拡大する
WIDTH: Final = 1100
HEIGHT: Final = 730
WINDOW_SCALE: Final = 1.0
SEED_DISPLAY_LIMIT: Final = 24

MINT: Final = (94, 246, 200)
AMBER: Final = (255, 186, 92)
VIOLET: Final = (216, 155, 255)
PINK: Final = (255, 118, 136)

NIGHT: Final = (9, 14, 27)
PANEL: Final = (17, 27, 45)
FRAME: Final = (44, 68, 91)
INK: Final = (235, 244, 255)
MUTED: Final = (151, 175, 197)
POWERED_COLOR: Final = MINT
STORED_COLOR: Final = AMBER

FONT: Final = ("Noto Sans CJK JP", "DejaVu Sans", "Arial")
MONO: Final = ("DejaVu Sans Mono", "Courier New")

type RGB = tuple[int, int, int]
type RGBA = tuple[int, int, int, int]
type Shortcut = tuple[str, str, str]  # 識別子、操作名、キー表記


_BUTTON_FONT_SIZE: Final = 12
_BUTTON_BORDER_WIDTH: Final = 1
_OPAQUE_ALPHA: Final = 255
_PRIMARY_HOVER: Final = (160, 255, 226)
_SECONDARY_HOVER: Final = (31, 57, 73)
_GRID_FIRST_Y: Final = 24
_GRID_SPACING: Final = 26
_GRID_COLOR: Final = (13, 22, 37)
_GUIDE_INSET: Final = 38
_GUIDE_ROWS: Final = (662, 42)

# フッターの操作名とキーキャップの文字サイズ・余白
_SHORTCUT_ACTION_SIZE: Final = 11
_SHORTCUT_KEY_SIZE: Final = 10
_SHORTCUT_KEY_HEIGHT: Final = 24
_SHORTCUT_KEY_CHAR_WIDTH: Final = 9
_SHORTCUT_KEY_PADDING: Final = 6
_SHORTCUT_LABEL_GAP: Final = 7
_SHORTCUT_GROUP_GAP: Final = 16


def create_ui_manager() -> UIManager:
    """画面描画とウィジェットの入力判定に共通の拡大率を設定する。"""

    manager = UIManager()
    manager.camera.zoom = WINDOW_SCALE
    manager.camera.bottom_left = (0, 0)
    return manager


class Labels:
    """文字列のレイアウトを保存し、内容が変わったときだけ更新する。"""

    def __init__(self) -> None:
        """識別子ごとのテキストを保持する空のキャッシュを用意する。"""

        self._texts: dict[str, arcade.Text] = {}

    def draw(
        self,
        key: str,
        text: str,
        x: float,
        y: float,
        size: float,
        color: RGB | RGBA = INK,
        *,
        mono: bool = False,
        bold: bool = False,
        anchor_x: Literal["left", "center", "right"] = "left",
    ) -> arcade.Text:
        """識別子ごとにテキストを再利用して描画し、描いたラベルを返す。"""

        label = self._texts.get(key)
        if label is None:
            label = arcade.Text(
                text,
                x,
                y,
                color,
                size,
                bold=bold,
                font_name=MONO if mono else FONT,
                anchor_x=anchor_x,
                anchor_y="center",
            )
            self._texts[key] = label
        else:
            if label.text != text:
                label.text = text
            label.position = x, y
            label.color = color
        label.draw()
        return label


def draw_shortcut(
    labels: Labels, key: str, action: str, binding: str, right: float, y: float
) -> float:
    """キーキャップと操作名を右端に揃えて描き、グループの左端を返す。"""

    # 操作名の実際の文字幅を使ってキーキャップの位置を決める
    label = labels.draw(
        f"{key}_action",
        action,
        right,
        y,
        _SHORTCUT_ACTION_SIZE,
        MUTED,
        anchor_x="right",
    )
    width = len(binding) * _SHORTCUT_KEY_CHAR_WIDTH + 2 * _SHORTCUT_KEY_PADDING
    left = right - label.content_width - _SHORTCUT_LABEL_GAP - width
    cap = arcade.LBWH(left, y - _SHORTCUT_KEY_HEIGHT / 2, width, _SHORTCUT_KEY_HEIGHT)

    arcade.draw_rect_filled(cap, PANEL)
    arcade.draw_rect_outline(cap, FRAME)
    labels.draw(
        f"{key}_key",
        binding,
        cap.x,
        y,
        _SHORTCUT_KEY_SIZE,
        INK,
        mono=True,
        bold=True,
        anchor_x="center",
    )
    return left


def draw_shortcut_row(
    labels: Labels, shortcuts: tuple[Shortcut, ...], right: float, y: float
) -> None:
    """ショートカットを右から一定間隔で並べ、指定された順序で一列に描く。"""

    for key, action, binding in reversed(shortcuts):
        left = draw_shortcut(labels, key, action, binding, right, y)
        right = left - _SHORTCUT_GROUP_GAP


def add_button(
    manager: UIManager,
    rect: arcade.Rect,
    label: str,
    action: Callable[[], None],
    *,
    primary: bool = False,
) -> UIFlatButton:
    """既存の配色を適用した Arcade ボタンを登録する。"""

    styles = {
        state: UIFlatButton.UIStyle(
            font_name=FONT,
            font_size=_BUTTON_FONT_SIZE,
            font_color=(text[0], text[1], text[2], _OPAQUE_ALPHA),
            bg=(background[0], background[1], background[2], _OPAQUE_ALPHA),
            border=(border[0], border[1], border[2], _OPAQUE_ALPHA),
            border_width=_BUTTON_BORDER_WIDTH,
        )
        for state, text, background, border in (
            (
                "normal",
                NIGHT if primary else INK,
                MINT if primary else PANEL,
                MINT if primary else FRAME,
            ),
            (
                "hover",
                NIGHT if primary else INK,
                _PRIMARY_HOVER if primary else _SECONDARY_HOVER,
                MINT,
            ),
            (
                "press",
                NIGHT if primary else INK,
                MINT if primary else _SECONDARY_HOVER,
                MINT,
            ),
            ("disabled", MUTED, PANEL, FRAME),
        )
    }

    button = manager.add(
        UIFlatButton(
            x=rect.left,
            y=rect.bottom,
            width=rect.width,
            height=rect.height,
            text=label,
            style=styles,
        )
    )

    @button.event("on_click")
    def on_click(event: UIOnClickEvent) -> None:
        """Arcade のクリックイベントから操作を実行する。"""
        action()

    return button


def backdrop() -> None:
    """夜の監視画面を想定した背景とガイドを描く。"""

    arcade.draw_rect_filled(arcade.LBWH(0, 0, WIDTH, HEIGHT), NIGHT)

    for y in range(_GRID_FIRST_Y, HEIGHT, _GRID_SPACING):
        arcade.draw_line(0, y, WIDTH, y, _GRID_COLOR)

    for y in _GUIDE_ROWS:
        arcade.draw_line(_GUIDE_INSET, y, WIDTH - _GUIDE_INSET, y, FRAME)
