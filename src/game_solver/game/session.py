"""人間が1ターンずつ操作するためのセッションを提供する。"""

from __future__ import annotations

from game_solver.core import GameSessionBase

from .action import Action
from .engine import GameEngine
from .problem import Problem
from .state import State


class GameSession(GameSessionBase[Problem, State, Action]):
    """一局を公式ルールで進め、確定した操作と状態を記録する。"""

    def __init__(self, problem: Problem, *, engine: GameEngine | None = None) -> None:
        """盤面の初期状態から開始する。

        engine を渡すと、同じ問題についてプレビューなどと通電キャッシュを
        共有できる。指定したエンジンの問題が異なる場合は ValueError を送出する。
        """
        self._engine = GameEngine(problem) if engine is None else engine

        if self._engine.problem != problem:
            raise ValueError("Engine problem does not match the session problem")

        super().__init__(problem, self._engine.initial_state())

    def legal_actions(self) -> tuple[Action, ...]:
        """現在の状態で選べる操作を返す。"""

        return self._engine.legal_actions(self.state)

    def is_terminal(self) -> bool:
        """ゲームが終了したか判定する。"""

        return self._engine.is_terminal(self.state)

    def score(self) -> int:
        """現在の累積得点を返す。"""

        return self._engine.score(self.state)

    def _apply_action(self, state: State, action: Action) -> State:
        """公式エンジンで一手適用し、適用後の状態を返す。"""

        return self._engine.apply_action(state, action)

    def __str__(self) -> str:
        """現在の状態の文字列表現を返す。"""

        return str(self.state)

    def powered_cells(self) -> frozenset[tuple[int, int]]:
        """現在通電しているマスの座標を返す。"""

        return self._engine.powered_cells(self.state)
