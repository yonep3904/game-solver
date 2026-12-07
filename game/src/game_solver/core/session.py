"""1ターンずつ操作するセッションの抽象インターフェース。"""

from __future__ import annotations

from abc import ABC, abstractmethod


class GameSessionBase[ProblemT, StateT, ActionT](ABC):
    """固定の問題情報と、現在の状態を持つ1プレイ分のセッション。"""

    @property
    @abstractmethod
    def problem(self) -> ProblemT:
        """セッションの問題情報を返す。"""
        ...

    @property
    @abstractmethod
    def state(self) -> StateT:
        """現在の状態を返す。"""
        ...

    @abstractmethod
    def legal_actions(self) -> tuple[ActionT, ...]:
        """現在の合法手を返す。終了状態では空のタプルを返す。"""
        ...

    @abstractmethod
    def is_terminal(self) -> bool:
        """ゲームが終了したか判定する。"""
        ...

    @abstractmethod
    def score(self) -> int:
        """現在の累積得点を返す。"""
        ...

    @abstractmethod
    def step(self, action: ActionT) -> StateT:
        """合法手を適用し、更新後の状態を返す。

        Raises:
            ValueError: 操作が合法でない場合。現在の状態は変わらない。
        """
        ...
