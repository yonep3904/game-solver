"""人間が1ターンずつ操作するためのセッションを提供する。"""

from __future__ import annotations

from game_solver.core import GameSessionBase

from .action import Action
from .engine import GameEngine
from .problem import Problem
from .state import State


class GameSession(GameSessionBase[Problem, State, Action]):
    """一つの問題を公式ルールで進め、現在の状態を保持する。"""

    def __init__(self, problem: Problem) -> None:
        """指定された問題の初期状態からセッションを開始する。"""
        self._engine = GameEngine(problem)
        self._state = self._engine.initial_state()

    @property
    def problem(self) -> Problem:
        """セッションの問題情報を返す。"""
        return self._engine.problem

    @property
    def state(self) -> State:
        """現在の状態を返す。"""
        return self._state

    def legal_actions(self) -> tuple[Action, ...]:
        """現在の状態で選べる操作を返す。"""
        return self._engine.legal_actions(self._state)

    def is_terminal(self) -> bool:
        """ゲームが終了したか判定する。"""
        return self._engine.is_terminal(self._state)

    def score(self) -> int:
        """現在の累積得点を返す。"""
        return self._engine.score(self._state)

    def step(self, action: Action) -> State:
        """操作を1ターン分適用し、更新後の状態を返す。

        Raises:
            ValueError: 操作が合法でない場合。現在の状態は変わらない。
        """
        self._state = self._engine.apply_action(self._state, action)
        return self._state

    def __str__(self) -> str:
        """現在の状態の文字列表現を返す。"""
        return str(self._state)

    def powered_cells(self) -> frozenset[tuple[int, int]]:
        """現在通電しているマスの座標を返す。"""

        return self._engine.powered_cells(self._state)
