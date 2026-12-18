"""手動プレイとソルバ再生に固有の画面操作と表示。"""

from collections.abc import Callable
from typing import Final

import arcade

from ..logic import ManualPlay, SolverReplay
from .game_view import GameView
from .interface import Shortcut, add_button
from .result import TITLE_BUTTON_AREA, draw_replay_result
from .sidebar import (
    CONFIRM_AREA,
    MANUAL_SHORTCUTS,
    RESET_AREA,
    WAIT_AREA,
    draw_manual_sidebar,
    draw_replay_sidebar,
)

# 盤面座標の y 軸は下向きに増える
_CURSOR_DIRECTIONS: Final = {
    arcade.key.UP: (0, -1),
    arcade.key.DOWN: (0, 1),
    arcade.key.LEFT: (-1, 0),
    arcade.key.RIGHT: (1, 0),
}


class ManualGameView(GameView[ManualPlay]):
    """手動の盤面操作と得点予測を表示する。"""

    def __init__(
        self, play: ManualPlay, seed: int, return_to_title: Callable[[], None]
    ) -> None:
        """手動プレイ用の確定、待機、取消ボタンを用意する。"""

        super().__init__(
            play,
            seed,
            retry_label="Play again",
        )

        self._return_to_title = return_to_title
        self.title_button = add_button(
            self.ui, TITLE_BUTTON_AREA, "Return to title", return_to_title
        )

        self.confirm = add_button(
            self.ui,
            CONFIRM_AREA,
            "Confirm rotation",
            self._confirm,
            primary=True,
        )
        self.wait = add_button(
            self.ui,
            WAIT_AREA,
            "Hold position",
            self._wait,
        )
        self.reset = add_button(
            self.ui,
            RESET_AREA,
            "Clear preview",
            self._reset,
        )
        self._sync_mode_buttons()

    def _on_board_hover(self, position: tuple[int, int] | None) -> None:
        """マウスが指すマスを操作対象にする。"""

        self.play.set_cursor(position)

    def _on_board_click(self, position: tuple[int, int] | None) -> None:
        """クリックしたマスを操作対象にして回転候補を切り替える。"""

        self.play.set_cursor(position)
        self._cycle_rotation()

    def _cycle_rotation(self) -> None:
        """操作対象の回転候補を切り替え、手動ボタンの状態を更新する。"""

        self.play.cycle_rotation()
        self._sync_mode_buttons()

    def _confirm(self) -> None:
        """確定可能な候補があるときに回転を確定する。"""

        if self.play.can_confirm:
            self.play.confirm()
            self._sync_mode_buttons()

    def _wait(self) -> None:
        """待機を確定し、手動ボタンの状態を更新する。"""

        self.play.wait()
        self._sync_mode_buttons()

    def _reset(self) -> None:
        """回転候補を取り消し、手動ボタンの状態を更新する。"""

        self.play.reset()
        self._sync_mode_buttons()

    def _on_board_key(self, symbol: int) -> None:
        """操作対象の移動、回転、確定、待機、取消のキー操作を処理する。"""

        if self.play.accepts_input:
            if symbol in _CURSOR_DIRECTIONS:
                self.play.move_cursor(*_CURSOR_DIRECTIONS[symbol])
            elif symbol == arcade.key.TAB:
                self._cycle_rotation()
            elif symbol == arcade.key.ENTER:
                self._confirm()
            elif symbol == arcade.key.SPACE:
                self._wait()
            elif symbol == arcade.key.ESCAPE:
                self._reset()

    def _draw_mode_sidebar(self) -> None:
        """手動プレイのサイドバーを描く。"""

        draw_manual_sidebar(
            self.labels,
            self.play.score_preview,
            is_animating=self.play.progress.effects is not None,
        )

    def _mode_shortcuts(self) -> tuple[Shortcut, ...]:
        """プレイ中の手動操作ガイドを返す。"""

        return MANUAL_SHORTCUTS if not self.play.progress.finished else ()

    def _on_result_escape(self) -> None:
        """手動プレイのリザルトからタイトルに戻る。"""

        self._return_to_title()

    def _sync_mode_buttons(self) -> None:
        """現在の候補と進行に合わせて手動ボタンの操作可否を更新する。"""

        play = self.play

        self.confirm.disabled = not play.can_confirm
        self.wait.disabled = not play.accepts_input
        self.reset.disabled = not play.can_confirm
        self.title_button.visible = play.progress.finished

        for button in (self.confirm, self.wait, self.reset):
            button.visible = not play.progress.finished


class SolverReplayView(GameView[SolverReplay]):
    """再生中のソルバ名と結果の計測時間を表示する。"""

    def __init__(self, play: SolverReplay, seed: int) -> None:
        """ソルバ再生用の画面を用意する。"""

        super().__init__(
            play,
            seed,
            retry_label="Replay",
        )

    def _draw_mode_sidebar(self) -> None:
        """再生中のソルバ名を描く。"""

        draw_replay_sidebar(self.labels, self.play.solver_name)

    def _draw_mode_result(self) -> None:
        """再生結果にソルバ名と解答時間を描く。"""

        draw_replay_result(
            self.labels, self.play.solver_name, self.play.solver_elapsed_sec
        )

    def _on_result_escape(self) -> None:
        """再生結果で Escape が押されたらウィンドウを閉じる。"""

        self.window.close()
