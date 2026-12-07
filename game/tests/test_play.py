"""手動プレイ CLI とセッションの接続を検査する。"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

import pytest

from game_solver.game import Problem, Wait


def test_play_accepts_only_displayed_action_numbers(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """不正な入力を読み直し、選ばれた合法手でプレイを進める。"""

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    import play

    problem = Problem()
    session = Mock()
    session.is_terminal.side_effect = [False, False, False, True]
    session.legal_actions.return_value = (Wait(),)
    session.score.return_value = 7
    create_problem = Mock(return_value=problem)
    create_session = Mock(return_value=session)
    monkeypatch.setattr(play.Game, "create_problem", create_problem)
    monkeypatch.setattr(play, "GameSession", create_session)
    monkeypatch.setattr("builtins.input", Mock(side_effect=["abc", "-1", "0"]))

    assert play.run(play.parse_args(["--seed", "42"])) == 0
    create_problem.assert_called_once_with(42)
    create_session.assert_called_once_with(problem)
    session.step.assert_called_once_with(Wait())
    assert "終了。得点 7" in capsys.readouterr().out
