"""対戦の採点と計測範囲を検査する。"""

from __future__ import annotations

import csv
from collections.abc import Sequence
from pathlib import Path

import pytest

from game_solver.core import (
    GameBase,
    MatchRecord,
    MatchRecords,
    SolverBase,
    iter_matches,
    read_solver_name,
    run_arena,
    run_match,
    run_official_match,
)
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

    result = run_match(FixedGame(), FixedSolver(), problem)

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

    result = run_official_match(
        FixedGame(),
        path,
        seed=42,
        time_limit=time_limit,
        solver_type=Solver,
        action_codec=WiringActionCodec(),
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
    results = MatchRecords(
        (
            MatchRecord(None, solver, 0, "ok", 1.0, 0),
            MatchRecord(None, solver, 1, "timeout", 3.5, None),
            MatchRecord(None, solver, 2, "timeout", None, None),
        )
    )

    (summary,) = results.summarize()
    assert (summary.successful_games, summary.total_games) == (1, 3)
    assert summary.mean_score == 0
    assert summary.mean_elapsed_sec == 2.25

    output = tmp_path / "results.csv"
    results.to_csv(output)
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
        '"""TeamA"""\n'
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
        action_codec=TextCodec(),
        setup_limit=5.0,
        watchdog_grace=0.5,
    )

    assert [
        (record.name, record.path, record.seed, record.status, record.score)
        for record in result
    ] == [
        ("TeamA", path.resolve(), 42, "ok", 42),
        ("TeamA", path.resolve(), 43, "ok", 43),
    ]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ('""" TeamA """\nraise RuntimeError("executed")', "TeamA"),
        ('"""   """', None),
        ('class Solver:\n    """Not a module name"""', None),
    ],
)
def test_read_solver_name(tmp_path: Path, source: str, expected: str | None) -> None:
    """モジュールの Docstring だけを実行せずに取得する。"""

    path = tmp_path / "submission.py"
    path.write_text(source, encoding="utf-8")
    assert read_solver_name(path) == expected


def test_read_solver_name_uses_source_encoding(tmp_path: Path) -> None:
    """Python ソースのエンコーディング指定を尊重する。"""

    path = tmp_path / "submission.py"
    path.write_bytes('# coding: shift_jis\n"""チームA"""\n'.encode("shift_jis"))
    assert read_solver_name(path) == "チームA"


def test_iter_matches_runs_lazily_and_skips_completed_matches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """試合単位で結果を返し、指定された組み合わせの問題生成も省略する。"""

    path = tmp_path / "submission.py"
    path.write_text(
        '"""TeamA"""\n'
        "from game_solver.core import SolverBase\n"
        "class TextSolver(SolverBase[int, str]):\n"
        "    def solve(self, problem):\n"
        "        return [str(problem)]\n",
        encoding="utf-8",
    )
    game = TextGame()
    generated_seeds: list[int] = []

    def create_problem(seed: int) -> int:
        """生成された seed を保持する。"""

        generated_seeds.append(seed)
        return seed

    def should_skip(name: str | None, solver_path: Path, seed: int) -> bool:
        """実施済みのチーム・seed の組み合わせを除外する。"""

        assert solver_path == path.resolve()
        return (name, seed) == ("TeamA", 43)

    monkeypatch.setattr(game, "create_problem", create_problem)
    matches = iter_matches(
        game,
        [path],
        [42, 43, 44],
        time_limit=1.0,
        solver_type=SolverBase,
        action_codec=TextCodec(),
        setup_limit=5.0,
        watchdog_grace=0.5,
        should_skip=should_skip,
    )
    assert generated_seeds == []
    first = next(matches)
    assert (first.name, first.seed, first.status, first.score) == (
        "TeamA",
        42,
        "ok",
        42,
    )
    assert generated_seeds == [42]
    (last,) = matches
    assert (last.name, last.seed, last.status, last.score) == ("TeamA", 44, "ok", 44)
    assert generated_seeds == [42, 44]


def test_run_arena_records_invalid_source(tmp_path: Path) -> None:
    """名前を解析できない提出物も準備エラーの試合結果として記録する。"""

    path = tmp_path / "invalid.py"
    path.write_text("def invalid(:", encoding="utf-8")
    with pytest.raises(SyntaxError):
        read_solver_name(path)

    (record,) = run_arena(
        TextGame(),
        [path],
        [42],
        time_limit=1.0,
        solver_type=SolverBase,
        action_codec=TextCodec(),
        setup_limit=5.0,
        watchdog_grace=0.5,
    )
    assert record.name is None
    assert record.status == "setup_error"
    assert record.score is None
