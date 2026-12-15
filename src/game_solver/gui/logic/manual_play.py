"""人間による候補選択、得点予測、一手の確定。"""

from game_solver.game import Problem, Rotate, State, Wait

from .board_view import BoardView, ScorePreview
from .play_progress import PlayProgress
from .turn_effects import PointEvent


class ManualPlay:
    """手動操作を候補の表示と公式の一手に変換する。"""

    def __init__(self, problem: Problem) -> None:
        """指定盤面で手動プレイを開始する。"""

        self.progress = PlayProgress(problem)

        self._selected: Rotate | None = None
        self.preview: State | None = None

        self._update_wait_points()

    def restart(self) -> None:
        """同じ盤面を、候補を解除した初期状態から遊び直す。"""

        self.progress.restart()
        self._clear_selection()

        self._update_wait_points()

    def update(self, dt: float) -> tuple[PointEvent, ...]:
        """選択中の回転表示を維持しながら演出を進める。"""

        return self.progress.update(dt, self.selected_position)

    @property
    def board_view(self) -> BoardView:
        """選択中の候補を反映した盤面の表示状態を返す。"""

        return self.progress.board_view(self.preview, self.selected_position)

    @property
    def accepts_input(self) -> bool:
        """盤面への手動操作を受け付けられるかを返す。"""

        return self.progress.ready

    @property
    def can_confirm(self) -> bool:
        """現在選択している回転を手動で確定できるかを返す。"""

        return self.accepts_input and self._selected is not None

    @property
    def selected_position(self) -> tuple[int, int] | None:
        """選択枠を表示するマスの座標を返す。"""

        return (
            (self._selected.x, self._selected.y) if self._selected is not None else None
        )

    @property
    def score_preview(self) -> ScorePreview:
        """手動プレイの待機と、選択中の回転による得点見込みを返す。"""

        gain = (
            self.preview.total_score - self.progress.state.total_score
            if self.preview is not None
            else None
        )
        return ScorePreview(self._wait_points, gain)

    def can_rotate_at(self, x: int, y: int) -> bool:
        """現在、指定マスで手動の回転候補を選択できるかを返す。"""

        return self.accepts_input and bool(
            self.progress.analysis.rotation_actions(self.progress.state, x, y)
        )

    def reset(self) -> None:
        """候補状態を破棄して確定盤面の表示へ戻す。"""

        if not self.accepts_input:
            return

        self._return_selected()
        self._clear_selection()

    def select(self, x: int, y: int) -> None:
        """指定マスの次の候補を試し、一周で選択を解除する。"""

        if not self.accepts_input:
            return

        choices = self.progress.analysis.rotation_actions(self.progress.state, x, y)
        if not choices:
            return

        # 候補のインデックスを決定する
        if self._selected is not None and self._selected in choices:
            # 前回の選択と同じマスなら次の候補へ進める
            index = choices.index(self._selected) + 1
        else:
            # 新しいマスを選択した場合は最初の候補を選ぶ
            index = 0
            self._return_selected()  # 前の選択は元の角度へ戻す

        # 回転演出の登録
        self.progress.aim_choice(x, y, index, len(choices))

        # 候補状態を更新する
        if index == len(choices):
            self._clear_selection()
        else:
            self._selected = choices[index]
            self.preview = self.progress.preview_action(self._selected)

    def confirm(self) -> None:
        """選択中の回転を確定する。

        Raises:
            ValueError: 確定する回転が選択されていない場合。
        """

        if self._selected is None:
            raise ValueError("No rotation is selected")

        if self.accepts_input:
            self.progress.commit(self._selected)
            self._clear_selection()
            self._update_wait_points()

    def wait(self) -> None:
        """選択中の回転を取り消し、待機を一手確定する。"""

        if self.accepts_input:
            self.reset()
            self.progress.commit(Wait())
            self._update_wait_points()

    def _return_selected(self) -> None:
        """選択中の配線を確定状態の角度へ戻す。"""

        if self._selected is not None:
            self.progress.return_rotation(self._selected.x, self._selected.y)

    def _clear_selection(self) -> None:
        """候補の操作とプレビュー状態を破棄する。"""

        self._selected = None
        self.preview = None

    def _update_wait_points(self) -> None:
        """確定状態を基準に、次の待機で得る点数を更新する。"""

        if self.progress.session.is_terminal():
            self._wait_points = 0
            return

        self._wait_points = (
            self.progress.preview_action(Wait()).total_score
            - self.progress.state.total_score
        )
