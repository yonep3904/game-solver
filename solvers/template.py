"""競技に提出するソルバーを作成するためのテンプレート。"""

from __future__ import annotations

from game_solver.game import Action, GameEngine, Problem, Solver  # noqa: F401


class MySolver(Solver):
    """参加者の戦略を実装する。"""

    def solve(self, problem: Problem) -> list[Action]:
        """問題を解き、ゲーム終了までの操作を順に返す。"""
        raise NotImplementedError
