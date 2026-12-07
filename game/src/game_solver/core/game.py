"""問題生成と提出された操作列の公式採点を定義する。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence


class GameBase[ProblemT, ActionT](ABC):
    """ソルバーに渡す問題と、対戦基盤が使う採点の抽象インターフェース。"""

    @abstractmethod
    def create_problem(self, seed: int) -> ProblemT:
        """同じ seed から同じ問題を生成する。"""
        ...

    @abstractmethod
    def score(self, problem: ProblemT, actions: Sequence[ActionT]) -> int:
        """初期状態から操作列を再生し、終了時の得点を返す。

        Raises:
            ValueError: 不正な操作、終了前の列の途切れ、終了後の余分な操作がある場合。
        """
        ...
