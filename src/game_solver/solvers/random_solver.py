"""公式エンジンを使って合法手を無作為に選ぶ基準ソルバー。"""

from __future__ import annotations

from random import Random

from game_solver.game import Action, GameEngine, Problem, Solver


class RandomSolver(Solver):
    """各ターンの合法手を一様に選び、終了までの操作列を返す。"""

    def __init__(self, seed: int | None = None) -> None:
        """合法手の選択に使う乱数生成器を初期化する。"""

        self.rng = Random(seed)

    def solve(self, problem: Problem) -> list[Action]:
        """公式エンジンでシミュレーションしながら操作列を作る。"""

        engine = GameEngine(problem)
        state = engine.initial_state()
        actions: list[Action] = []

        while not engine.is_terminal(state):
            action = self.rng.choice(engine.legal_actions(state))
            state = engine.apply_action(state, action)
            actions.append(action)

        return actions
