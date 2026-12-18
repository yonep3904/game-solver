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

        self._cursor_position: tuple[int, int] | None = None
        self._preview_action: Rotate | None = None
        self.preview: State | None = None

        self._update_wait_points()

    def restart(self) -> None:
        """同じ盤面を、候補を解除した初期状態から遊び直す。"""

        self.progress.restart()
        self._cursor_position = None
        self._clear_preview()

        self._update_wait_points()

    def update(self, dt: float) -> tuple[PointEvent, ...]:
        """選択中の回転表示を維持しながら演出を進める。"""

        return self.progress.update(dt, self.preview_position)

    @property
    def board_view(self) -> BoardView:
        """選択中の候補を反映した盤面の表示状態を返す。"""

        return self.progress.board_view(
            self.preview,
            self.preview_position,
            self.cursor_position if self.accepts_input else None,
        )

    @property
    def accepts_input(self) -> bool:
        """盤面への手動操作を受け付けられるかを返す。"""

        return self.progress.ready

    @property
    def can_confirm(self) -> bool:
        """現在選択している回転を手動で確定できるかを返す。"""

        return self.accepts_input and self._preview_action is not None

    @property
    def cursor_position(self) -> tuple[int, int] | None:
        """現在の操作対象を示す白枠の座標を返す。"""

        return self._cursor_position

    @property
    def preview_position(self) -> tuple[int, int] | None:
        """回転プレビューの緑枠を表示するマスの座標を返す。"""

        return (
            (self._preview_action.x, self._preview_action.y)
            if self._preview_action is not None
            else None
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
        """現在の確定状態で、指定マスに回転候補があるかを返す。"""

        return bool(self.progress.analysis.rotation_actions(self.progress.state, x, y))

    def set_cursor(self, position: tuple[int, int] | None) -> None:
        """回転可能なマスを操作対象にし、対象外のマスでは白枠を解除する。"""

        self._cursor_position = (
            position if position is not None and self.can_rotate_at(*position) else None
        )

    def move_cursor(self, dx: int, dy: int) -> None:
        """十字キーの方向に操作対象を移動し、未選択時は初期位置を復元する。"""

        if abs(dx) + abs(dy) != 1:
            raise ValueError("Cursor movement must be a cardinal direction")

        if not self.accepts_input:
            return

        if self.cursor_position is None:
            self.set_cursor(self._cursor_origin())
            return

        position = self.progress.analysis.next_rotatable_position(
            self.progress.state, self.cursor_position, dx, dy
        )
        self.set_cursor(position)

    def _cursor_origin(self) -> tuple[int, int] | None:
        """プレビュー、直近の回転手、盤面の先頭の順に操作対象の復元位置を求める。"""

        if self.preview_position is not None:
            return self.preview_position

        # 待機には座標がないため、直近の回転手まで履歴を遡る
        for action, _ in reversed(self.progress.session.history):
            if isinstance(action, Rotate):
                return action.x, action.y

        positions = self.progress.analysis.rotatable_positions(self.progress.state)
        return positions[0] if positions else None

    def reset(self) -> None:
        """候補状態を破棄して確定盤面の表示へ戻す。"""

        if not self.accepts_input:
            return

        self._return_preview()
        self._clear_preview()

    def cycle_rotation(self) -> None:
        """操作対象の次の回転候補を試し、一周でプレビューを解除する。"""

        if not self.accepts_input or self.cursor_position is None:
            return

        x, y = self.cursor_position
        choices = self.progress.analysis.rotation_actions(self.progress.state, x, y)
        if not choices:
            return

        # 候補のインデックスを決定する
        if self._preview_action is not None and self._preview_action in choices:
            # 前回の選択と同じマスなら次の候補へ進める
            index = choices.index(self._preview_action) + 1
        else:
            # 新しいマスを選択した場合は最初の候補を選ぶ
            index = 0
            self._return_preview()  # 前の選択は元の角度へ戻す

        # 回転演出の登録
        self.progress.aim_choice(x, y, index, len(choices))

        # 候補状態を更新する
        if index == len(choices):
            self._clear_preview()
        else:
            self._preview_action = choices[index]
            self.preview = self.progress.preview_action(self._preview_action)

    def confirm(self) -> None:
        """選択中の回転を確定する。

        Raises:
            ValueError: 確定する回転が選択されていない場合。
        """

        if self._preview_action is None:
            raise ValueError("No rotation is selected")

        if self.accepts_input:
            self.progress.commit(self._preview_action)
            self._clear_preview()
            self._update_wait_points()

    def wait(self) -> None:
        """選択中の回転を取り消し、待機を一手確定する。"""

        if self.accepts_input:
            self.reset()
            self.progress.commit(Wait())
            self._update_wait_points()

    def _return_preview(self) -> None:
        """選択中の配線を確定状態の角度へ戻す。"""

        if self._preview_action is not None:
            self.progress.return_rotation(
                self._preview_action.x, self._preview_action.y
            )

    def _clear_preview(self) -> None:
        """候補の操作とプレビュー状態を破棄する。"""

        self._preview_action = None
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
