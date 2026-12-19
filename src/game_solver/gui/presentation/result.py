"""リザルトの共通表示とソルバ再生の詳細表示。"""

from typing import Final

import arcade

from .interface import (
    ACCENT_COLOR,
    HEIGHT,
    MUTED_TEXT_COLOR,
    PANEL_COLOR,
    RESULT_OVERLAY_COLOR,
    SEED_DISPLAY_LIMIT,
    WIDTH,
    Labels,
)

# 盤面を暗くするオーバーレイと結果パネルの枠
_RESULT_AREA: Final = arcade.LBWH(290, 174, 520, 386)
_RESULT_STROKE: Final = 2
_RESULT_BUTTON_Y: Final = 209
_RESULT_BUTTON_HEIGHT: Final = 46
_RESULT_BUTTON_GAP: Final = 12
_RESULT_BUTTON_MARGIN: Final = 23
_RESULT_BUTTON_MAX_WIDTH: Final = 210

# 共通ラベルの縦座標と文字サイズ。横位置はパネルの中央に揃える
_RESULT_HEADING: Final = (517, 16)
_RESULT_SCORE: Final = (440, 40)
_RESULT_DETAIL: Final = (370, 13)

# ソルバ再生専用のラベル位置、文字サイズ、表示桁数の上限
_SOLVER_NAME_LABEL: Final = (328, 12)
_SOLVE_TIME_LABEL: Final = (286, 12)
_SOLVE_TIME_DECIMALS: Final = 3
_SOLVER_RESULT_NAME_LIMIT: Final = 48


def result_button_areas(count: int) -> tuple[arcade.Rect, ...]:
    """リザルトのボタンをパネル中央に等間隔で並べるための領域を返す。"""

    gaps = (count - 1) * _RESULT_BUTTON_GAP
    width = min(
        _RESULT_BUTTON_MAX_WIDTH,
        (_RESULT_AREA.width - 2 * _RESULT_BUTTON_MARGIN - gaps) / count,
    )
    left = _RESULT_AREA.x - (width * count + gaps) / 2
    return tuple(
        arcade.LBWH(
            left + index * (width + _RESULT_BUTTON_GAP),
            _RESULT_BUTTON_Y,
            width,
            _RESULT_BUTTON_HEIGHT,
        )
        for index in range(count)
    )


def draw_result(labels: Labels, *, seed: int, score: int, turns: int) -> None:
    """結果の背景、得点、ターン数と seed を描く。"""

    # 最終盤面を背後に残し、半透明の幕と結果パネルを重ねる
    arcade.draw_rect_filled(arcade.LBWH(0, 0, WIDTH, HEIGHT), RESULT_OVERLAY_COLOR)
    box = _RESULT_AREA
    arcade.draw_rect_filled(box, PANEL_COLOR)
    arcade.draw_rect_outline(box, ACCENT_COLOR, _RESULT_STROKE)

    # 見出しと最終得点を中央に置き、その下にプレイ情報を表示する
    draw = labels.draw
    draw(
        "result_title",
        "SHIFT COMPLETE",
        _RESULT_AREA.x,
        *_RESULT_HEADING,
        ACCENT_COLOR,
        mono=True,
        anchor_x="center",
    )
    draw(
        "result_score",
        f"{score} pt",
        _RESULT_AREA.x,
        *_RESULT_SCORE,
        bold=True,
        anchor_x="center",
    )

    turn_label = "turn" if turns == 1 else "turns"
    draw(
        "result_detail",
        f"{turns} {turn_label}  /  Seed {str(seed)[:SEED_DISPLAY_LIMIT]}",
        _RESULT_AREA.x,
        *_RESULT_DETAIL,
        MUTED_TEXT_COLOR,
        mono=True,
        anchor_x="center",
    )


def draw_replay_result(labels: Labels, solver_name: str, elapsed_sec: float) -> None:
    """再生結果にソルバ名と解答の計測時間を描く。"""

    labels.draw(
        "result_solver",
        solver_name[:_SOLVER_RESULT_NAME_LIMIT],
        _RESULT_AREA.x,
        *_SOLVER_NAME_LABEL,
        anchor_x="center",
    )

    labels.draw(
        "solve_time",
        f"Solve time  {elapsed_sec:.{_SOLVE_TIME_DECIMALS}f} s",
        _RESULT_AREA.x,
        *_SOLVE_TIME_LABEL,
        ACCENT_COLOR,
        mono=True,
        anchor_x="center",
    )
