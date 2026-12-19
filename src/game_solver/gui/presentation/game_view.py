"""Arcade の入力イベントとプレイ画面。"""

from typing import Final, Protocol

import arcade

from game_solver.game import BatteryFacility, EmergencyFacility, Facility

from ..logic import BoardView, PointEvent
from ..logic.play_progress import PlayProgress
from .board import BoardRenderer
from .effects import BoardEffects
from .interface import (
    MUTED_TEXT_COLOR,
    Labels,
    Shortcut,
    add_button,
    backdrop,
    create_ui_manager,
)
from .result import RETRY_BUTTON_AREA, draw_result
from .sidebar import draw_sidebar

# 加点効果音の音量
_CHIME_VOLUME: Final = 0.20

# 施設の補足ラベルの座標と文字サイズ
_DETAIL_LABEL: Final = (53, 687, 11)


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
        self.retry_button = add_button(
            self.ui,
            RETRY_BUTTON_AREA,
            retry_label,
            self._retry,
            primary=True,
        )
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
        self.retry_button.visible = finished

    def _sync_mode_buttons(self) -> None:
        """進行が変わったときにモード固有のボタン状態を同期する。"""

    def _retry(self) -> None:
        """同じ盤面でセッションと画面の粒子を初期化する。"""

        self.play.restart()
        self._sync_result_buttons()
        self._sync_mode_buttons()
        self.fx = BoardEffects(self.board)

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
            effects=progress.effects,
            turn=progress.state.turn,
            limit=progress.problem.turn_limit,
            muted=self.muted,
            shortcuts=self._mode_shortcuts(),
        )
        self._draw_mode_sidebar()
        self._draw_hover(hover)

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

    def _draw_hover(self, pos: tuple[int, int] | None) -> None:
        """カーソル下の施設の得点と特殊条件を画面上部に表示する。"""

        if pos is None or self.play.progress.finished:
            return

        x, y = pos
        cell = self.play.progress.problem.board[y][x]
        match cell:
            case EmergencyFacility(points=points, bonus=reward, deadline=deadline):
                lighting = self.board.lighting
                emergency = lighting.board.emergency_at(x, y, deadline)
                if lighting.emergency_remaining(x, y, emergency):
                    caption = f"Emergency  ·  {points} pt/turn  ·  First power by turn {deadline}: +{reward}"
                else:
                    caption = f"Facility  ·  {points} pt/turn"
            case BatteryFacility(points=points, capacity=capacity):
                caption = (
                    f"Battery  ·  {points} pt/turn  ·  Stores {capacity} turns of power"
                )
            case Facility(points=points):
                caption = f"Facility  ·  {points} pt/turn"
            case _:
                return

        self.labels.draw("detail", caption, *_DETAIL_LABEL, MUTED_TEXT_COLOR)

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
