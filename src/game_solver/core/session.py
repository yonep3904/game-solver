"""1ターンずつ操作するセッションの抽象インターフェース。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TurnTransition[StateT, ActionT]:
    """確定した一手の操作と、その前後の状態。"""

    before: StateT
    action: ActionT
    after: StateT


class GameSessionBase[ProblemT, StateT, ActionT](ABC):
    """固定の問題と、1 プレイ分の確定状態・操作履歴を保持する。

    履歴の状態と操作は参照で保持する。実装側は一度渡した状態や
    操作を変更せず、状態遷移では入力状態を変更しないこと。
    """

    def __init__(self, problem: ProblemT, initial_state: StateT) -> None:
        """初期状態から、確定した操作がないセッションを開始する。"""

        self._problem = problem
        self._initial_state = initial_state
        self._history: list[tuple[ActionT, StateT]] = []

    @property
    def problem(self) -> ProblemT:
        """セッションの固定の問題を返す。"""

        return self._problem

    @property
    def initial_state(self) -> StateT:
        """プレイ開始時の状態を返す。"""

        return self._initial_state

    @property
    def history(self) -> tuple[tuple[ActionT, StateT], ...]:
        """確定した操作と適用後の状態を古い順に返す。"""

        return tuple(self._history)

    @property
    def state(self) -> StateT:
        """最後に確定した状態を返す。操作前は初期状態を返す。"""

        return self._history[-1][1] if self._history else self._initial_state

    @property
    def last_transition(self) -> TurnTransition[StateT, ActionT] | None:
        """直近の確定手と前後の状態を返す。操作前は None を返す。"""

        if not self._history:
            return None

        action, after = self._history[-1]
        before = self._history[-2][1] if len(self._history) > 1 else self._initial_state

        return TurnTransition(before, action, after)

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

    def step(self, action: ActionT) -> StateT:
        """一手を確定して履歴に追加し、適用後の状態を返す。

        Raises:
            ValueError: 不正手または終了後の操作。確定状態と履歴は変わらない。
        """

        after = self._apply_action(self.state, action)
        self._history.append((action, after))

        return after

    @abstractmethod
    def _apply_action(self, state: StateT, action: ActionT) -> StateT:
        """公式ルールで次の状態を求め、不正手では ValueError を送出する。"""
        ...
