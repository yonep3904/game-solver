"""手動プレイ CLI とセッションの接続を検査する。"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

import pytest

from game_solver.game import DOWN, UP, Facility, PowerPlant, Problem, Wire


def test_play_accepts_only_displayed_action_numbers(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """不正な入力を読み直し、選ばれた合法手でプレイを進める。"""

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    import play

    problem = Problem(((PowerPlant(), Wire(UP | DOWN), Facility(7)),), turn_limit=1)
    create_problem = Mock(return_value=problem)
    read_input = Mock(side_effect=["abc", "-1", "1"])
    monkeypatch.setattr(play.Game, "create_problem", create_problem)
    monkeypatch.setattr("builtins.input", read_input)

    assert play.run(play.parse_args(["--seed", "42"])) == 0
    create_problem.assert_called_once_with(42)
    assert read_input.call_count == 3
    output = capsys.readouterr().out
    assert "[0] Wait()" in output
    assert "[1] Rotate(" in output
    assert output.count("表示された操作の番号を入力してください。") == 2
    assert "終了。得点 7" in output
