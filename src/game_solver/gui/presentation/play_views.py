"""手動プレイとソルバ再生に固有の画面操作と表示。"""

from collections.abc import Callable

import arcade

from ..logic import ManualPlay, SolverReplay
from .game_view import GameView
from .interface import add_button
from .result import TITLE_BUTTON_AREA, draw_replay_result
from .sidebar import (
    CONFIRM_AREA,
    RESET_AREA,
    WAIT_AREA,
    draw_manual_shortcuts,
    draw_manual_sidebar,
    draw_replay_sidebar,
)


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

    def _on_board_click(self, x: float, y: float) -> None:
        """盤面のクリックから回転候補を選ぶ。"""

        if not self.play.accepts_input:
            return

        pos = self.board.position_at(x, y)
        if pos is not None:
            self.play.select(*pos)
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
        """確定、待機、取消のキー操作を処理する。"""

        if self.play.accepts_input:
            if symbol == arcade.key.ENTER:
                self._confirm()
            elif symbol == arcade.key.SPACE:
                self._wait()
            elif symbol == arcade.key.ESCAPE:
                self._reset()

    def _rotatable_hover(self, hover: tuple[int, int] | None) -> tuple[int, int] | None:
        """現在選択できる配線だけにホバー枠を表示する。"""

        return hover if hover is not None and self.play.can_rotate_at(*hover) else None

    def _draw_mode_sidebar(self) -> None:
        """手動プレイのサイドバーを描く。"""

        draw_manual_sidebar(
            self.labels,
            self.play.score_preview,
            is_animating=self.play.progress.effects is not None,
        )

        if not self.play.progress.finished:
            draw_manual_shortcuts(self.labels)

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
