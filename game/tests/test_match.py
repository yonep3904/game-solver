"""対戦の採点と計測範囲を検査する。"""

from __future__ import annotations

import csv
from collections.abc import Sequence
from pathlib import Path

import pytest

from game_solver.core import (
    ArenaFailure,
    ArenaResult,
    ArenaRow,
    GameBase,
    SolverBase,
    evaluate_solver,
    run_arena,
    run_match,
)
from game_solver.core.match import MatchResult
from game_solver.game import (
    Action,
    Facility,
    Game,
    PowerPlant,
    Problem,
    Rotate,
    Solver,
    Wait,
)
from game_solver.game.codec import WiringActionCodec


class FixedGame(Game):
    """公式エンジンの完成前でも対戦処理を検査できるゲーム。"""

    def create_problem(self, seed: int) -> Problem:
        """対戦処理に渡す問題を作る。"""

        return Problem(((PowerPlant(), Facility(1)),), turn_limit=2)

    def score(self, problem: Problem, actions: Sequence[Action]) -> int:
        """定めた操作列だけを受け入れる。"""

        if tuple(actions) != (Rotate(1, 2, 3), Wait()):
            raise ValueError("Invalid actions")

        return 7


class FixedSolver(Solver):
    """常に同じ操作列を返すソルバー。"""

    def solve(self, problem: Problem) -> list[Action]:
        """採点可能な操作列を返す。"""
        return [Rotate(1, 2, 3), Wait()]


def test_evaluate_solver_keeps_problem_and_measures_without_a_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """開発用評価は指定の問題を保持し、実行時間を理由に失格にしない。"""

    ticks = iter((0.0, 7.0))
    monkeypatch.setattr("game_solver.core.match.perf_counter", lambda: next(ticks))
    problem = Problem(((PowerPlant(), Facility(1)),), turn_limit=4)

    result = evaluate_solver(FixedGame(), FixedSolver(), problem)

    assert result.problem is problem
    assert result.status == "ok"
    assert result.elapsed_sec == 7.0
    assert result.score == 7
    assert result.actions == (Rotate(1, 2, 3), Wait())


@pytest.mark.parametrize(
    ("load", "init", "solve", "time_limit", "status", "reported"),
    [
        (
            "sleep(0.4)",
            "sleep(0.4)",
            "return [Rotate(1, 2, 3), Wait()]",
            0.5,
            "ok",
            True,
        ),
        ("pass", "pass", "sleep(0.5)", 0.3, "timeout", True),
        ("pass", "pass", "sleep(30)", 0.2, "timeout", False),
        (
            "raise RuntimeError('load failed')",
            "pass",
            "pass",
            0.5,
            "setup_error",
            False,
        ),
        ("sleep(30)", "pass", "pass", 0.5, "setup_timeout", False),
        ("pass", "pass", "return [object()]", 0.5, "invalid_actions", True),
        ("pass", "pass", "return [Rotate(True, 2, 3)]", 0.5, "invalid_actions", True),
        ("pass", "pass", "return [Wait()]", 0.5, "invalid_actions", True),
        (
            "pass",
            "pass",
            "raise RuntimeError('solve failed')",
            0.5,
            "solver_error",
            True,
        ),
    ],
)
def test_file_match_timing(
    tmp_path: Path,
    load: str,
    init: str,
    solve: str,
    time_limit: float,
    status: str,
    reported: bool,
) -> None:
    """準備と解答を別々に制限し、実測の超過と強制停止を区別する。"""

    path = tmp_path / "submission.py"
    path.write_text(
        "from time import sleep\n"
        "from game_solver.game import Rotate, Solver, Wait\n"
        f"{load}\n"
        "class SubmittedSolver(Solver):\n"
        "    def __init__(self, seed=42):\n"
        f"        {init}\n"
        "    def solve(self, problem):\n"
        f"        {solve}\n",
        encoding="utf-8",
    )

    result = run_match(
        FixedGame(),
        path,
        seed=42,
        time_limit=time_limit,
        solver_type=Solver,
        codec=WiringActionCodec(),
        setup_limit=1.0 if status == "setup_timeout" else 5.0,
        watchdog_grace=0.5,
    )

    assert result.problem == FixedGame().create_problem(42)
    assert result.actions == ((Rotate(1, 2, 3), Wait()) if status == "ok" else None)
    assert result.status == status
    assert result.score == (7 if status == "ok" else None)
    assert (result.elapsed_sec is not None) == reported
    if status == "timeout" and result.elapsed_sec is not None:
        assert result.elapsed_sec > time_limit


def test_aggregate_results_and_write_csv(tmp_path: Path) -> None:
    """得点0と実測値の欠損を区別して集計・出力する。"""

    solver = Path("solver.py")
    results = ArenaResult(
        (
            ArenaRow(solver, 0, MatchResult(0, "ok", elapsed_sec=1.0, score=0)),
            ArenaRow(solver, 1, ArenaFailure(1, "timeout", elapsed_sec=3.5)),
            ArenaRow(solver, 2, ArenaFailure(2, "timeout")),
        )
    )

    (summary,) = results.summarize_results()
    assert (summary.successful_games, summary.total_games) == (1, 3)
    assert summary.mean_score == 0
    assert summary.mean_elapsed_sec == 2.25

    output = tmp_path / "results.csv"
    results.write_results_csv(output)
    with output.open(newline="", encoding="utf-8") as source:
        first, second, third = csv.DictReader(source)

    assert first["score"] == "0"
    assert second["elapsed_sec"] == "3.5"
    assert third["elapsed_sec"] == ""
    assert third["score"] == ""


class TextGame(GameBase[int, str]):
    """文字列の操作を採点するテスト用ゲーム。"""

    def create_problem(self, seed: int) -> int:
        """seed を問題として返す。"""
        return seed

    def score(self, problem: int, actions: Sequence[str]) -> int:
        """問題を文字列にした操作を採点する。"""
        if tuple(actions) != (str(problem),):
            raise ValueError("Invalid actions")
        return problem


class TextCodec:
    """文字列の操作を JSON 文字列として往復させる。"""

    def encode(self, action: str) -> str:
        """転送用の接頭辞を付ける。"""
        return f"text:{action}"

    def decode(self, value: object) -> str:
        """転送用の接頭辞を外す。"""
        if not isinstance(value, str) or not value.startswith("text:"):
            raise ValueError("Invalid text action")
        return value.removeprefix("text:")


def test_file_match_with_text_codec(tmp_path: Path) -> None:
    """配線ゲームと異なる問題・操作・ソルバー型でも対戦できる。"""

    path = tmp_path / "submission.py"
    path.write_text(
        "from game_solver.core import SolverBase\n"
        "class TextSolver(SolverBase[int, str]):\n"
        "    def solve(self, problem):\n"
        "        return [str(problem)]\n",
        encoding="utf-8",
    )

    result = run_arena(
        TextGame(),
        [path],
        [42, 43],
        time_limit=1.0,
        solver_type=SolverBase,
        codec=TextCodec(),
        setup_limit=5.0,
        watchdog_grace=0.5,
    )

    assert [
        (row.solver, row.seed, row.result.problem, row.result.status, row.result.score)
        for row in result.rows
    ] == [
        (path.resolve(), 42, 42, "ok", 42),
        (path.resolve(), 43, 43, "ok", 43),
    ]
    assert [row.result.actions for row in result.rows] == [("42",), ("43",)]
