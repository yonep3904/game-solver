"""1手先の獲得得点が最大の手を選ぶ貪欲ソルバー。"""

from __future__ import annotations

from game_solver.game import Action, GameEngine, Problem, Solver, Wait


class GreedySolver(Solver):
    """各ターンで即時得点が最大になる手を選ぶ。"""

    def solve(self, problem: Problem) -> list[Action]:
        """1手先読みの貪欲法で操作列を構築する。"""

        engine = GameEngine(problem)
        state = engine.initial_state()
        actions: list[Action] = []

        while not engine.is_terminal(state):
            best_action: Action = Wait()
            best_state = engine.apply_action(state, best_action)
            best_score = best_state.total_score

            for action in engine.legal_actions(state):
                if isinstance(action, Wait):
                    continue

                next_state = engine.apply_action(state, action)
                if next_state.total_score > best_score:
                    best_action = action
                    best_state = next_state
                    best_score = next_state.total_score

            state = best_state
            actions.append(best_action)

        return actions
