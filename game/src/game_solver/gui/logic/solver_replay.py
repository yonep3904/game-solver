"""検証済みのソルバ操作列を時間順に再生する。"""

from typing import Final

from game_solver.core import MatchResult
from game_solver.game import Action, Problem, Rotate

from .board_view import BoardView
from .play_progress import PlayProgress
from .turn_effects import PointEvent

_REPLAY_START_DELAY: Final = 0.65
_REPLAY_TURN_DELAY: Final = 0.17


class SolverReplay:
    """ソルバの操作列と再生間隔を管理する。"""

    def __init__(
        self,
        result: MatchResult[Problem, Action],
        solver_name: str,
        next_action_in: float = _REPLAY_START_DELAY,
    ) -> None:
        """採点に成功した解答を再生する。

        Raises:
            ValueError: 採点に失敗したか、操作列が記録されていない場合。
        """

        if result.status != "ok" or result.actions is None:
            raise ValueError(f"{result.status}: {result.error or solver_name}")

        self.progress = PlayProgress(result.problem)

        self._actions = result.actions
        self.solver_name = solver_name
        self.solver_elapsed_sec = result.elapsed_sec

        self._start_delay = next_action_in
        self._next_action_in = next_action_in

    def restart(self) -> None:
        """同じ盤面と操作列を最初から再生する。"""

        self.progress.restart()
        self._next_action_in = self._start_delay

    def update(self, dt: float) -> tuple[PointEvent, ...]:
        """演出後の残り時間で再生間隔を進め、今回の加点を返す。"""

        effects = self.progress.effects
        effects_remaining = effects.remaining if effects is not None else 0.0

        events = self.progress.update(dt)

        if self.progress.ready:
            self._next_action_in -= max(0.0, dt - effects_remaining)
            if self._next_action_in <= 0:
                self._play_next_action()
                self._next_action_in = _REPLAY_TURN_DELAY

        return events

    @property
    def board_view(self) -> BoardView:
        """再生中の盤面の表示状態を返す。"""

        return self.progress.board_view()

    def _play_next_action(self) -> None:
        """次の手の回転を設定してから、共通の進行に一手を渡す。"""

        progress = self.progress
        action = self._actions[progress.state.turn]

        match action:
            case Rotate(x, y):
                choices = progress.analysis.rotation_actions(progress.state, x, y)
                progress.aim_choice(x, y, choices.index(action), len(choices))
            case _:
                pass

        progress.commit(action)
