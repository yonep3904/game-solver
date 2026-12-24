"""確定済みのプレイ履歴をターン単位で表示する画面。"""

from collections.abc import Callable
from functools import partial

import arcade

from ..logic import HistoryReview
from .board import BoardRenderer
from .interface import Labels, add_button, backdrop, create_ui_manager
from .sidebar import (
    HISTORY_BACK_AREA,
    HISTORY_NEXT_AREA,
    HISTORY_PREVIOUS_AREA,
    HISTORY_SHORTCUTS,
    draw_history_sidebar,
    draw_sidebar,
    draw_sidebar_shortcuts,
)


class HistoryView(arcade.View):
    """アニメーションを伴わずに盤面とターンごとの得点・操作を閲覧する。"""

    def __init__(
        self, review: HistoryReview, seed: int, return_to_results: Callable[[], None]
    ) -> None:
        """閲覧用の盤面と、ターン移動・リザルトへ戻る操作を用意する。"""

        super().__init__()
        self.review = review
        self.seed = seed
        self._return_to_results = return_to_results
        self.board = BoardRenderer(review.problem)
        self.labels = Labels()
        self.mouse: tuple[float, float] = (-1, -1)
        self.ui = create_ui_manager()

        self.previous_button = add_button(
            self.ui, HISTORY_PREVIOUS_AREA, "← 前のターン", partial(self._move, -1)
        )
        self.next_button = add_button(
            self.ui,
            HISTORY_NEXT_AREA,
            "次のターン →",
            partial(self._move, 1),
            primary=True,
        )
        add_button(self.ui, HISTORY_BACK_AREA, "結果に戻る", return_to_results)
        self._sync_buttons()

    def on_show_view(self) -> None:
        """履歴閲覧画面のボタンで入力を受け付ける。"""

        self.ui.enable()

    def on_hide_view(self) -> None:
        """リザルトへ戻るときにボタンの入力受付を解除する。"""

        self.ui.disable()

    def _sync_buttons(self) -> None:
        """履歴の端では対応するターン移動ボタンを無効にする。"""

        self.previous_button.disabled = not self.review.can_go_back
        self.next_button.disabled = not self.review.can_go_forward

    def _move(self, delta: int) -> None:
        """閲覧位置を相対移動し、ボタンの状態を更新する。"""

        self.review.move(delta)
        self._sync_buttons()

    def _seek(self, turn: int) -> None:
        """指定されたターンへ移動し、ボタンの状態を更新する。"""

        self.review.seek(turn)
        self._sync_buttons()

    def on_key_press(self, symbol: int, modifiers: int) -> None:
        """履歴の前後・最初・最後への移動とリザルトへの復帰を処理する。"""

        if symbol == arcade.key.LEFT:
            self._move(-1)
        elif symbol == arcade.key.RIGHT:
            self._move(1)
        elif symbol == arcade.key.HOME:
            self._seek(0)
        elif symbol == arcade.key.END:
            self._seek(self.review.last_turn)
        elif symbol == arcade.key.ESCAPE:
            self._return_to_results()

    def on_mouse_motion(self, x: int, y: int, dx: int, dy: int) -> None:
        """施設の補足情報に使うマウス位置を保持する。"""

        self.mouse = self.ui.adjust_mouse_coordinates(x, y)

    def on_draw(self) -> None:
        """現在のターンの確定盤面と履歴情報、操作ボタンを描く。"""

        self.clear()
        self.ui.camera.use()
        backdrop()

        # 確定状態の静的な表示なので、通電や加点の演出は渡さない
        self.board.draw(self.review.board_view, None)
        self.board.draw_detail(self.board.position_at(*self.mouse))
        draw_sidebar(
            self.labels,
            seed=self.seed,
            score=self.review.state.total_score,
            turn=self.review.turn,
            limit=self.review.last_turn,
        )
        draw_history_sidebar(
            self.labels, gain=self.review.gain, action=self.review.action
        )
        draw_sidebar_shortcuts(self.labels, HISTORY_SHORTCUTS)
        self.ui.draw()
