"""プレイ履歴の確定状態をターン単位で閲覧する。"""

from game_solver.game import Action, GameSession, Problem, Rotate, State

from .board_view import BoardView, BoardViewFactory


class HistoryReview:
    """保存済みのプレイ履歴と現在閲覧しているターンを管理する。"""

    def __init__(self, session: GameSession, board_views: BoardViewFactory) -> None:
        """初期状態を含む確定済みの履歴を取得し、ターン0から閲覧を開始する。"""

        if session.problem != board_views.problem:
            raise ValueError("Board views do not match the history problem")

        self._board_views = board_views
        # 状態と操作は不変なので、履歴の参照を保持するだけで元のプレイから独立できる
        self._frames: tuple[tuple[Action | None, State], ...] = (
            (None, session.initial_state),
            *session.history,
        )
        self._turn = 0

    @property
    def problem(self) -> Problem:
        """閲覧対象の固定の問題を返す。"""

        return self._board_views.problem

    @property
    def turn(self) -> int:
        """現在閲覧しているターン番号を返す。"""

        return self._turn

    @property
    def last_turn(self) -> int:
        """閲覧可能な最後のターン番号を返す。"""

        return len(self._frames) - 1

    @property
    def state(self) -> State:
        """現在のターンの確定状態を返す。"""

        return self._frames[self._turn][1]

    @property
    def action(self) -> Action | None:
        """現在の状態に遷移したときの操作を返す。初期状態では None。"""

        return self._frames[self._turn][0]

    @property
    def actions(self) -> tuple[Action, ...]:
        """閲覧対象のプレイ全体の確定済み操作列を返す。"""

        return tuple(action for action, _ in self._frames if action is not None)

    @property
    def gain(self) -> int:
        """現在のターンで実際に獲得した点数を返す。"""

        if self._turn == 0:
            return 0

        before = self._frames[self._turn - 1][1]
        return self.state.total_score - before.total_score

    @property
    def board_view(self) -> BoardView:
        """現在の確定状態と、そのターンの回転位置を静的な盤面として返す。"""

        action = self.action
        position = (action.x, action.y) if isinstance(action, Rotate) else None
        return self._board_views.snapshot(self.state, action_position=position)

    @property
    def can_go_back(self) -> bool:
        """前のターンが存在するかを返す。"""

        return self._turn > 0

    @property
    def can_go_forward(self) -> bool:
        """次のターンが存在するかを返す。"""

        return self._turn < self.last_turn

    def seek(self, turn: int) -> None:
        """閲覧範囲内の指定ターンへ移動し、範囲外は最初か最後に揃える。"""

        self._turn = max(0, min(turn, self.last_turn))

    def move(self, delta: int) -> None:
        """現在のターンから相対的に閲覧位置を移動する。"""

        self.seek(self._turn + delta)
