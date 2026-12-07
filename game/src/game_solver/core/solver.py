"""一括提出型ソルバーの抽象インターフェースを定義する。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence


class SolverBase[ProblemT, ActionT](ABC):
    """与えられた問題に対し、プレイ全体の操作列を返すソルバー。"""

    @abstractmethod
    def solve(self, problem: ProblemT) -> Sequence[ActionT]:
        """初期状態からゲーム終了まで適用する操作を実行順に返す。"""
        ...
