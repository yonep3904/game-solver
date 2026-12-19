"""手動プレイ CLI とセッションの接続を検査する。"""

from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

import pytest

from game_solver.game import DOWN, UP, Facility, PowerPlant, Problem, Wire


@pytest.mark.parametrize("is_tty", [False, True])
def test_play_accepts_only_displayed_action_numbers(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], is_tty: bool
) -> None:
    """不正な入力を読み直し、選ばれた合法手でプレイを進める。"""

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    import play_cui

    problem = Problem(((PowerPlant(), Wire(UP | DOWN), Facility(7)),), turn_limit=1)
    create_problem = Mock(return_value=problem)
    read_input = Mock(side_effect=["abc", "-1", "1"])
    monkeypatch.setattr(play_cui.Game, "create_problem", create_problem)
    monkeypatch.setattr("builtins.input", read_input)
    monkeypatch.setattr(play_cui.sys.stdout, "isatty", lambda: is_tty)

    assert play_cui.main(play_cui.parse_args(["--seed", "42"])) == 0
    create_problem.assert_called_once_with(42)
    assert read_input.call_count == 3
    output = capsys.readouterr().out
    assert "[0] Wait()" in output
    assert "[1] Rotate(" in output
    assert output.count("表示された操作の番号を入力してください。") == 2
    assert output.count("Problem (initial board)") == 4
    assert output.count("State (current board)") == 4
    assert output.count("Turn: 0/1  Total score: 0") == 3
    assert "Turn: 1/1  Total score: 7" in output
    assert ("\x1b[" in output) == is_tty
    assert "終了。得点 7" in output


def test_play_exits_on_eof(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """入力が終了した場合は、最終得点を表示せず正常終了する。"""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    import play_cui

    problem = Problem(((PowerPlant(), Wire(UP | DOWN), Facility(7)),), turn_limit=1)
    monkeypatch.setattr(play_cui.Game, "create_problem", Mock(return_value=problem))
    monkeypatch.setattr("builtins.input", Mock(side_effect=EOFError))

    assert play_cui.main(play_cui.parse_args([])) == 0
    output = capsys.readouterr().out
    assert "Turn: 0/1  Total score: 0" in output
    assert "終了。得点" not in output


def test_gui_main_starts_manual_play(monkeypatch: pytest.MonkeyPatch) -> None:
    """手動プレイの seed が解析結果から GUI の起動処理へ渡される。"""

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    import play_gui

    gui = ModuleType("game_solver.gui")
    run_game = Mock()
    gui.__dict__["run_game"] = run_game
    monkeypatch.setitem(sys.modules, "game_solver.gui", gui)

    assert play_gui.main(play_gui.parse_args(["--seed", "42"])) == 0
    run_game.assert_called_once_with(42)
    run_game.reset_mock()
    assert play_gui.main(play_gui.parse_args([])) == 0
    run_game.assert_called_once_with(None)


@pytest.mark.parametrize(("seed_args", "seed"), [([], 0), (["--seed", "42"], 42)])
def test_gui_main_visualizes_solver(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    seed_args: list[str],
    seed: int,
) -> None:
    """ソルバ再生のパスと seed を渡し、解答エラー時の終了コードを維持する。"""

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    import play_gui

    gui = ModuleType("game_solver.gui")

    path = Path("solvers/example.py")
    settings = Mock()
    problem = settings.return_value.create_problem.return_value
    solve = Mock()
    visualize = Mock()
    gui.__dict__.update(BoardSettings=settings, solve=solve, run_visualizer=visualize)
    monkeypatch.setitem(sys.modules, "game_solver.gui", gui)

    args = play_gui.parse_args(["--solver", str(path), *seed_args])
    assert play_gui.main(args) == 0
    settings.assert_called_once_with(seed)
    solve.assert_called_once_with(path, problem)
    visualize.assert_called_once_with(seed, solve.return_value, solver_name=path.name)

    solve.side_effect = ValueError("Invalid submission")
    assert play_gui.main(args) == 2
    assert "play_gui.py: error: Invalid submission" in capsys.readouterr().err
