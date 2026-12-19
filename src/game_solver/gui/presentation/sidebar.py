"""得点欄と手動・自動再生のサイドバー表示。"""

from typing import Final

import arcade

from game_solver.game import Action, Rotate, Wait

from ..logic import ScorePreview, TurnEffects
from .effects import SCORE_GAIN_SLOT_COUNT, score_gains
from .interface import (
    ACCENT_COLOR,
    BORDER_COLOR,
    INACTIVE_COLOR,
    MUTED_TEXT_COLOR,
    PANEL_COLOR,
    SEED_DISPLAY_LIMIT,
    TEXT_COLOR,
    Labels,
    Shortcut,
    draw_shortcut_row,
)

# サイドバーの位置と大きさ、ターン数の表示桁数
_TURN_DIGITS: Final = 2
_SIDEBAR_AREA: Final = arcade.LBWH(755, 63, 309, 574)

# 共通ラベルの座標と文字サイズ
_SCORE_LABEL: Final = (1008, 575, 48)
_SCORE_UNIT_LABEL: Final = (1044, 554, 24)
# 加点表示は総スコアの数字の上に集め、候補ごとに高さを変える
_SCORE_GAIN_X_MIN: Final = _SIDEBAR_AREA.x
_SCORE_GAIN_X_MAX: Final = _SCORE_LABEL[0] + 12
_SCORE_GAIN_Y: Final = 610
_SCORE_GAIN_Y_OFFSETS: Final = (0, 13, 4, 16, 8)
_SCORE_GAIN_FONT_SIZE: Final = 16
_SCORE_GAIN_POSITIONS: Final = tuple(
    (
        _SCORE_GAIN_X_MIN
        + (_SCORE_GAIN_X_MAX - _SCORE_GAIN_X_MIN) * slot / (SCORE_GAIN_SLOT_COUNT - 1),
        _SCORE_GAIN_Y + offset,
    )
    for slot, offset in enumerate(_SCORE_GAIN_Y_OFFSETS)
)
_TURN_LABEL: Final = (775, 497, 14)
_SEED_LABEL: Final = (775, 444, 12)

# ターン進行バーの始点、長さ、線幅
_TURN_BAR_X: Final = 775
_TURN_BAR_Y: Final = 472
_TURN_BAR_LENGTH: Final = 269
_TURN_BAR_STROKE: Final = 4

# 手動操作ボタンの位置と大きさ
CONFIRM_AREA: Final = arcade.LBWH(775, 201, 270, 43)
WAIT_AREA: Final = arcade.LBWH(775, 150, 270, 40)
RESET_AREA: Final = arcade.LBWH(775, 101, 270, 38)

# 履歴閲覧ボタンの位置と大きさ
HISTORY_PREVIOUS_AREA: Final = arcade.LBWH(775, 150, 130, 40)
HISTORY_NEXT_AREA: Final = arcade.LBWH(915, 150, 130, 40)
HISTORY_BACK_AREA: Final = arcade.LBWH(775, 101, 270, 38)

# ソルバ名の表示上限
_SOLVER_NAME_LIMIT: Final = 29

# 手動プレイ用の得点見込みと案内のラベル
_GAIN_LABEL: Final = (775, 395, 14)
_MANUAL_STATUS_LABEL: Final = (775, 361, 15)
_UPPER_HINT_LABEL: Final = (775, 322, 12)
_LOWER_HINT_LABEL: Final = (775, 297, 12)

# 履歴閲覧用の見出しと確定した操作の表示
_HISTORY_HEADER_LABEL: Final = (775, 687, 14)
_HISTORY_ACTION_HEADING: Final = (775, 344, 12)
_HISTORY_ACTION_LABEL: Final = (775, 310, 15)

# フッターのキーキャップ右端と共通の縦位置
_SHORTCUT_Y: Final = 22
_SHORTCUT_RIGHT: Final = 1044
MANUAL_SHORTCUTS: Final[tuple[Shortcut, ...]] = (
    ("move", "Move", "↑↓←→"),
    ("rotate", "Rotate", "Tab"),
    ("confirm", "Confirm", "Enter"),
    ("hold", "Hold", "Space"),
    ("clear", "Clear", "Esc"),
)

HISTORY_SHORTCUTS: Final[tuple[Shortcut, ...]] = (
    ("history_move", "Move", "←→"),
    ("history_jump", "First/Last", "Home/End"),
    ("history_back", "Back", "Esc"),
)

# ソルバ再生用のラベル配置
_SOLVER_LABEL: Final = (775, 395, 15)
_REPLAY_STATUS_LABEL: Final = (775, 358, 12)


def draw_sidebar(
    labels: Labels,
    *,
    seed: int,
    score: int,
    turn: int,
    limit: int,
) -> None:
    """プレイモードと履歴閲覧で共通の得点・ターン・seedを描く。"""

    draw = labels.draw

    arcade.draw_rect_filled(_SIDEBAR_AREA, PANEL_COLOR)
    arcade.draw_rect_outline(_SIDEBAR_AREA, BORDER_COLOR)

    draw("score", str(score), *_SCORE_LABEL, TEXT_COLOR, bold=True, anchor_x="right")
    draw("score_unit", "pt", *_SCORE_UNIT_LABEL, TEXT_COLOR, anchor_x="right")
    draw(
        "turn",
        f"TURN  {turn:0{_TURN_DIGITS}d} / {limit:0{_TURN_DIGITS}d}",
        *_TURN_LABEL,
        ACCENT_COLOR,
        mono=True,
    )

    # バー全体を描き、その上に消化済みターンの割合を重ねる
    arcade.draw_line(
        _TURN_BAR_X,
        _TURN_BAR_Y,
        _TURN_BAR_X + _TURN_BAR_LENGTH,
        _TURN_BAR_Y,
        INACTIVE_COLOR,
        _TURN_BAR_STROKE,
    )
    fraction = turn / limit if limit else 0
    arcade.draw_line(
        _TURN_BAR_X,
        _TURN_BAR_Y,
        _TURN_BAR_X + _TURN_BAR_LENGTH * fraction,
        _TURN_BAR_Y,
        ACCENT_COLOR,
        _TURN_BAR_STROKE,
    )

    draw(
        "seed",
        f"SEED  {str(seed)[:SEED_DISPLAY_LIMIT]}",
        *_SEED_LABEL,
        MUTED_TEXT_COLOR,
        mono=True,
    )


def draw_sidebar_shortcuts(labels: Labels, shortcuts: tuple[Shortcut, ...]) -> None:
    """現在の画面で使用できる操作ガイドを共通のフッター位置に描く。"""

    draw_shortcut_row(labels, shortcuts, _SHORTCUT_RIGHT, _SHORTCUT_Y)


def draw_score_gains(
    labels: Labels, effects: TurnEffects | None, turn_number: int
) -> None:
    """スコアの上側の割り当て位置に、加点を固定したままフェードさせる。"""

    for gain in score_gains(effects, turn_number=turn_number):
        x, y = _SCORE_GAIN_POSITIONS[gain.slot]
        labels.draw(
            f"score_gain:{gain.index}",
            f"+{gain.points}",
            x,
            y,
            _SCORE_GAIN_FONT_SIZE,
            (*gain.color, gain.alpha),
            mono=True,
            bold=True,
            anchor_x="center",
        )


def draw_manual_sidebar(
    labels: Labels, score_preview: ScorePreview, *, is_animating: bool
) -> None:
    """手動プレイの得点予測と入力案内を描く。"""

    draw = labels.draw

    # 現在の選択を確定した場合に得られる点数を、同じ位置に表示する
    rotation_gain = score_preview.rotation_gain
    gain = score_preview.wait_gain if rotation_gain is None else rotation_gain
    draw(
        "gain",
        f"GAIN  {gain:+d} pt",
        *_GAIN_LABEL,
        MUTED_TEXT_COLOR if rotation_gain is None else ACCENT_COLOR,
        mono=True,
    )

    if is_animating:
        draw("status", "Powering the grid…", *_MANUAL_STATUS_LABEL, ACCENT_COLOR)

    # 操作案内は選択中や確定演出中も同じ位置に表示する
    draw("help", "Move with the arrow keys or mouse.", *_UPPER_HINT_LABEL)
    draw(
        "help_cycle",
        "Click or press Tab to rotate a wire.",
        *_LOWER_HINT_LABEL,
        MUTED_TEXT_COLOR,
    )


def draw_history_sidebar(labels: Labels, *, gain: int, action: Action | None) -> None:
    """履歴閲覧の見出しと、そのターンで確定した得点・操作を描く。"""

    draw = labels.draw
    draw(
        "history_header",
        "TURN HISTORY",
        *_HISTORY_HEADER_LABEL,
        ACCENT_COLOR,
        mono=True,
        bold=True,
    )
    draw(
        "history_gain",
        f"GAIN  {gain:+d} pt",
        *_GAIN_LABEL,
        MUTED_TEXT_COLOR if action is None else ACCENT_COLOR,
        mono=True,
    )

    match action:
        case Rotate(x, y):
            caption = f"ROTATE  ({x}, {y})"
        case Wait():
            caption = "WAIT"
        case None:
            caption = "INITIAL STATE"

    draw(
        "history_action_heading",
        "ACTION",
        *_HISTORY_ACTION_HEADING,
        MUTED_TEXT_COLOR,
        mono=True,
    )
    draw("history_action", caption, *_HISTORY_ACTION_LABEL, mono=True)


def draw_replay_sidebar(labels: Labels, solver_name: str) -> None:
    """再生中のソルバ名と自動再生の案内を描く。"""

    labels.draw("solver", solver_name[:_SOLVER_NAME_LIMIT], *_SOLVER_LABEL)
    labels.draw("auto", "Auto playing…", *_REPLAY_STATUS_LABEL, MUTED_TEXT_COLOR)
