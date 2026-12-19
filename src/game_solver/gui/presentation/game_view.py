"""Arcade の入力イベントとプレイ画面。"""

from collections.abc import Callable
from typing import Final, Protocol

import arcade

from ..logic import BoardView, HistoryReview, PointEvent
from ..logic.play_progress import PlayProgress
from .board import BoardRenderer
from .effects import BoardEffects
from .history_view import HistoryView
from .interface import (
    Labels,
    Shortcut,
    add_button,
    backdrop,
    create_ui_manager,
)
from .result import draw_result, result_button_areas
from .sidebar import draw_score_gains, draw_sidebar, draw_sidebar_shortcuts

# 加点効果音の音量
_CHIME_VOLUME: Final = 0.20


class PlayViewSource(Protocol):
    """共通のプレイ画面が使う進行操作と描画データ。"""

    @property
    def progress(self) -> PlayProgress:
        """確定状態と演出を参照するための進行を返す。"""
        ...

    @property
    def board_view(self) -> BoardView:
        """現在描画する盤面情報を返す。"""
        ...

    def update(self, dt: float) -> tuple[PointEvent, ...]:
        """進行を更新し、新たな加点イベントを返す。"""
        ...

    def restart(self) -> None:
        """同じ盤面で初手からやり直す。"""
        ...


class GameView[PlayT: PlayViewSource](arcade.View):
    """共通の進行ロジックを使って手動プレイとソルバ再生を表示する。"""

    def __init__(
        self,
        play: PlayT,
        seed: int,
        *,
        retry_label: str,
        return_to_title: Callable[[], None] | None = None,
    ) -> None:
        """盤面と両モードに共通する画面操作を用意する。"""

        super().__init__()

        self.play = play
        self.seed = seed
        self.board = BoardRenderer(play.progress.problem)
        self.fx = BoardEffects(self.board)
        self.labels = Labels()

        self.mouse: tuple[float, float] = (-1, -1)
        self.muted = False

        # 音源を読み込めない環境でもプレイできるようにする
        try:
            self.chime = arcade.load_sound(":resources:sounds/coin3.wav")
        except (OSError, ValueError):
            self.chime = None

        self.ui = create_ui_manager()
        areas = result_button_areas(3 if return_to_title is not None else 2)
        self.retry_button = add_button(
            self.ui,
            areas[0],
            retry_label,
            self._retry,
            primary=True,
        )
        self.history_button = add_button(
            self.ui, areas[1], "View history", self._open_history
        )
        result_buttons = [self.retry_button, self.history_button]
        if return_to_title is not None:
            result_buttons.append(
                add_button(self.ui, areas[2], "Return to title", return_to_title)
            )
        self._result_buttons = tuple(result_buttons)
        self._sync_result_buttons()

    def on_show_view(self) -> None:
        """ゲーム画面のボタンで入力を受け付ける。"""

        self.ui.enable()

    def on_hide_view(self) -> None:
        """画面を切り替えるときにボタンの入力受付を解除する。"""

        self.ui.disable()

    def _sync_result_buttons(self) -> None:
        """リザルトを表示している間だけ結果画面のボタンを表示する。"""

        finished = self.play.progress.finished
        for button in self._result_buttons:
            button.visible = finished

    def _sync_mode_buttons(self) -> None:
        """進行が変わったときにモード固有のボタン状態を同期する。"""

    def _retry(self) -> None:
        """同じ盤面でセッションと画面の粒子を初期化する。"""

        self.play.restart()
        self._sync_result_buttons()
        self._sync_mode_buttons()
        self.fx = BoardEffects(self.board)

    def _open_history(self) -> None:
        """完了したプレイの履歴閲覧画面に遷移する。"""

        progress = self.play.progress
        if progress.finished:
            review = HistoryReview(progress.session, progress.board_views)
            self.window.show_view(HistoryView(review, self.seed, self._show_result))

    def _show_result(self) -> None:
        """履歴閲覧から、このプレイのリザルトへ戻る。"""

        self.window.show_view(self)

    def on_update(self, delta_time: float) -> None:
        """ゲームと描画演出の時計を進める。"""

        events = self.play.update(delta_time)
        self._sync_result_buttons()
        self._sync_mode_buttons()
        self.fx.advance(delta_time, events)

        # 同じ更新で複数の施設が加点しても、効果音は一度だけ鳴らす
        if events and not self.muted and self.chime is not None:
            try:
                self.chime.play(volume=_CHIME_VOLUME)
            except (OSError, ValueError):
                self.chime = None

    def on_mouse_motion(self, x: int, y: int, dx: int, dy: int) -> None:
        """画面上のホバー位置を保持する。"""

        self.mouse = self.ui.adjust_mouse_coordinates(x, y)
        self._on_board_hover(self.board.position_at(*self.mouse))

    def on_mouse_press(self, x: int, y: int, button: int, modifiers: int) -> None:
        """プレイ中の盤面クリックを処理する。"""

        if button == arcade.MOUSE_BUTTON_LEFT and not self.play.progress.finished:
            position = self.board.position_at(*self.ui.adjust_mouse_coordinates(x, y))
            self._on_board_click(position)

    def on_key_press(self, symbol: int, modifiers: int) -> None:
        """共通のキー操作を処理し、プレイ中の操作を各画面へ渡す。"""

        if symbol == arcade.key.M:
            self.muted = not self.muted
        elif self.play.progress.finished:
            if symbol == arcade.key.ENTER:
                self._retry()
            elif symbol == arcade.key.ESCAPE:
                self._on_result_escape()
        else:
            self._on_board_key(symbol)

    def on_draw(self) -> None:
        """盤面、情報欄、得点オーバーレイの順に描く。"""

        self.clear()
        self.ui.camera.use()
        backdrop()

        # 盤面を描いたあと、伝搬パルスや加点の文字を重ねる
        hover = self.board.position_at(*self.mouse)
        self.board.draw(
            self.play.board_view,
            self.play.progress.effects,
        )
        self.fx.draw(self.play.progress.effects)

        progress = self.play.progress
        draw_sidebar(
            self.labels,
            seed=self.seed,
            score=progress.display_score,
            turn=progress.state.turn,
            limit=progress.problem.turn_limit,
        )
        draw_score_gains(self.labels, progress.effects, progress.state.turn)
        self._draw_mode_sidebar()

        sound = "Sound off" if self.muted else "Sound on"
        draw_sidebar_shortcuts(
            self.labels, (*self._mode_shortcuts(), ("sound", sound, "M"))
        )
        if not progress.finished:
            self.board.draw_detail(hover)

        # リザルトで盤面を覆ったあと、ボタンを最前面に描く
        if progress.finished:
            draw_result(
                self.labels,
                seed=self.seed,
                score=progress.display_score,
                turns=progress.state.turn,
            )
            self._draw_mode_result()
        self.ui.draw()

    def _on_result_escape(self) -> None:
        """リザルトで Escape が押されたときの画面操作を行う。"""

    def _on_board_click(self, position: tuple[int, int] | None) -> None:
        """プレイ中のクリックを処理する画面用のフック。"""

    def _on_board_key(self, symbol: int) -> None:
        """プレイ中のキー操作を処理する画面用のフック。"""

    def _on_board_hover(self, position: tuple[int, int] | None) -> None:
        """マウス移動で指された盤面位置を各表示モードに渡す。"""

    def _mode_shortcuts(self) -> tuple[Shortcut, ...]:
        """表示モード固有のショートカットを返す。"""

        return ()

    def _draw_mode_sidebar(self) -> None:
        """モード固有のサイドバー情報を描画する。"""

    def _draw_mode_result(self) -> None:
        """モード固有のリザルト情報を描画する。"""
