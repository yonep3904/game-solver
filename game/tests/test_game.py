"""ゲーム実装を開発者向けに検査する。"""

from __future__ import annotations

from copy import deepcopy
from random import Random
from time import perf_counter

import pytest

from game_solver.game import Action, Game, GameEngine, GameSession, Problem, State, Wait

pytestmark = pytest.mark.parametrize("seed", range(5))

MAX_STEPS = 100_000
MAX_PLAY_SEC = 5.0


def _play(problem: Problem, seed: int) -> tuple[list[Action], list[State], int]:
    """シード付きの合法手選択で、セッションの遷移と終了条件を検査する。"""

    rng = Random(seed)
    engine = GameEngine(problem)
    session = GameSession(problem)
    actions: list[Action] = []
    states = [session.state]

    # セッションが渡された問題を保持し、初期状態からプレイできることの確認
    assert session.problem == problem
    assert session.initial_state is session.state
    assert session.last_transition is None
    assert not session.is_terminal(), "初期状態が終了状態です"

    while not session.is_terminal():
        # 上限手数までに終了し、進行中は合法手があることの確認
        assert len(actions) < MAX_STEPS, "手数上限までに終了しません"
        legal = session.legal_actions()
        assert legal, "進行中の状態に合法手がありません"
        action = rng.choice(legal)
        state = session.state

        # 探索と手動プレイの遷移が一致し、直前の状態が保たれることの確認
        snapshot = deepcopy(state)
        expected = engine.apply_action(state, action)
        assert state == snapshot, "探索で入力状態が変わりました"
        assert session.step(action) == expected
        assert session.state == expected
        transition = session.last_transition
        assert transition is not None
        assert (transition.before, transition.action, transition.after) == (
            snapshot,
            action,
            expected,
        )
        assert state == snapshot, "手動プレイで直前の状態が変わりました"

        actions.append(action)
        states.append(session.state)

    # 終了状態に合法手がなく、得点が0以上の整数であることの確認
    assert not session.legal_actions()
    expected_history = tuple(zip(actions, states[1:], strict=True))
    assert session.history == expected_history
    with pytest.raises(ValueError):
        session.step(Wait())
    assert session.history == expected_history
    assert session.state is states[-1]
    score = session.score()
    assert type(score) is int
    assert score >= 0
    return actions, states, score


def test_seed_reproduces_problem_and_play(seed: int) -> None:
    """同じ seed で問題、操作列、状態の軌跡、最終得点を再現できる。"""

    game = Game()
    problem = game.create_problem(seed)
    play = _play(problem, seed)
    repeated_problem = game.create_problem(seed)

    assert repeated_problem == problem
    assert _play(repeated_problem, seed) == play


def test_session_score_matches_official_score(seed: int) -> None:
    """同じ問題と操作列で手動プレイと一括採点の最終得点が一致する。"""

    game = Game()
    problem = game.create_problem(seed)
    actions, _, score = _play(problem, seed)

    assert game.score(problem, actions) == score


def test_problem_generation_and_scoring_time(seed: int) -> None:
    """問題生成と一括採点の合計が時間の目安を超えない。"""

    game = Game()
    actions, _, _ = _play(game.create_problem(seed), seed)

    # 検査用の操作列を作る時間を除いた、問題生成と一括採点の時間の確認
    started_at = perf_counter()
    problem = game.create_problem(seed)
    game.score(problem, actions)
    elapsed = perf_counter() - started_at

    assert elapsed <= MAX_PLAY_SEC, f"問題生成と採点に {elapsed:.3f} 秒かかりました"
