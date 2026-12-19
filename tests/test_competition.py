"""参加者・運営者向け CLI の CSV 管理と提出検証を検査する。"""

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import Mock

import pytest

from game_solver.core import MatchRecord, MatchRecords


@pytest.fixture
def submission(tmp_path: Path) -> Path:
    """常に待機するチーム名付きの提出ファイルを作成する。"""

    path = tmp_path / "submission.py"
    path.write_text(
        '"""TeamA"""\n'
        "from game_solver.game import Solver, Wait\n"
        "class WaitSolver(Solver):\n"
        "    def solve(self, problem):\n"
        "        return [Wait()] * problem.turn_limit\n",
        encoding="utf-8",
    )
    return path


def test_validate_reports_all_name_errors_without_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """重複・名前欠落・構文エラー・読み込みエラーをまとめて表示する。"""

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    import competition

    first = tmp_path / "first.py"
    second = tmp_path / "second.py"
    unnamed = tmp_path / "unnamed.py"
    invalid = tmp_path / "invalid.py"
    missing = tmp_path / "missing.py"
    first.write_text('"""TeamA"""\nraise RuntimeError("executed")', encoding="utf-8")
    second.write_text('""" TeamA """', encoding="utf-8")
    unnamed.write_text('"""   """', encoding="utf-8")
    invalid.write_text("def invalid(:", encoding="utf-8")

    assert competition.main(competition.parse_args(["validate", str(first)])) == 0
    assert "TeamA" in capsys.readouterr().out
    assert (
        competition.main(
            competition.parse_args(
                ["validate", *map(str, (first, second, unnamed, invalid, missing))]
            )
        )
        == 1
    )
    errors = capsys.readouterr().err
    assert "Duplicate solver name 'TeamA'" in errors
    assert all(
        str(path) in errors for path in (first, second, unnamed, invalid, missing)
    )

    results = tmp_path / "results.csv"
    assert (
        competition.main(
            competition.parse_args(
                ["run", str(first), str(second), "--csv", str(results)]
            )
        )
        == 1
    )
    assert not results.exists()


def test_competition_resume_and_append(
    submission: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """失敗試合も実施済みとして扱い、追記の重複や意図しない上書きを拒否する。"""

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    import competition

    output = tmp_path / "results.csv"
    previous = MatchRecord(
        "TeamA", Path("other_machine/submission.py"), 10, "timeout", None, None
    )
    MatchRecords([previous]).to_csv(output)
    args = [
        "run",
        str(submission),
        "-n",
        "2",
        "--seed-start",
        "10",
        "--csv",
        str(output),
    ]
    original = output.read_bytes()

    assert competition.main(competition.parse_args(args)) == 1
    assert competition.main(competition.parse_args([*args, "--append"])) == 1
    assert output.read_bytes() == original

    # 既存の失敗試合は置き換えず、未実施の seed 11 だけ実行する。
    assert competition.main(competition.parse_args([*args, "--resume"])) == 1
    records = list(
        MatchRecords.from_csv(
            output, require_name=True, allow_duplicates=False, group_by="name"
        )
    )
    assert records[0] == previous
    assert len(records) == 2
    assert (records[1].name, records[1].seed, records[1].status) == ("TeamA", 11, "ok")

    # 全試合記録済みのときは実行結果が増えない。
    before = output.read_bytes()
    assert competition.main(competition.parse_args([*args, "--resume"])) == 1
    assert output.read_bytes() == before

    assert (
        competition.main(
            competition.parse_args(
                [
                    "run",
                    str(submission),
                    "-n",
                    "1",
                    "--seed-start",
                    "12",
                    "--csv",
                    str(output),
                    "--append",
                ]
            )
        )
        == 1
    )
    assert [record.seed for record in MatchRecords.from_csv(output)] == [10, 11, 12]


def test_competition_persists_each_match_before_next(
    submission: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """中断時に、実行済みの試合が CSV に残ることを確認する。"""

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    import competition

    output = tmp_path / "results.csv"
    record = MatchRecord("TeamA", submission, 0, "ok", 0.5, 10)

    def interrupt_after_match() -> Iterator[MatchRecord]:
        """最初の試合が保存されたことを確認して中断する。"""

        yield record
        assert list(MatchRecords.from_csv(output)) == [record]
        raise KeyboardInterrupt

    execute = Mock(return_value=interrupt_after_match())
    monkeypatch.setattr(competition, "iter_matches", execute)
    assert (
        competition.main(
            competition.parse_args(
                ["run", str(submission), "-n", "2", "--csv", str(output)]
            )
        )
        == 130
    )
    assert list(MatchRecords.from_csv(output)) == [record]
    assert execute.call_args.args[3] == competition.SOLVER_TIME_LIMIT_SEC


def test_participant_allows_duplicate_matches_when_appending(
    submission: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """参加者向け CLI では同じ seed の再評価を追記できる。"""

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    import arena

    output = tmp_path / "results.csv"
    args = [str(submission), "-n", "1", "--csv", str(output)]
    assert arena.main(arena.parse_args([str(submission), *args])) == 0
    assert "1位" in capsys.readouterr().out
    original = output.read_bytes()
    assert arena.main(arena.parse_args(args)) == 1
    assert output.read_bytes() == original
    assert arena.main(arena.parse_args([*args, "--append"])) == 0
    records = list(MatchRecords.from_csv(output))
    assert len(records) == 2
    assert all(record.seed == 0 and record.name == "TeamA" for record in records)
    assert records[0].score == records[1].score


def test_rank_combines_csv_and_validates_roster(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """CSV だけから順位を再計算し、記録がないチームや重複を検出する。"""

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    import competition

    first = tmp_path / "first.csv"
    second = tmp_path / "second.csv"
    MatchRecords(
        [
            MatchRecord("TeamA", Path("machine1/a.py"), 10, "ok", 1.0, 120),
            MatchRecord("TeamB", Path("machine1/b.py"), 10, "ok", 0.5, 50),
        ]
    ).to_csv(first)
    MatchRecords(
        [
            MatchRecord("TeamA", Path("machine2/a.py"), 11, "timeout", None, None),
            MatchRecord("TeamB", Path("machine2/b.py"), 11, "ok", 0.5, 60),
        ]
    ).to_csv(second)
    options = ["-n", "2", "--seed-start", "10", "--teams", "TeamA", "TeamB"]
    assert (
        competition.main(
            competition.parse_args(["rank", str(first), str(second), *options])
        )
        == 0
    )
    output = capsys.readouterr().out
    assert "1位 TeamA 合計得点 120 平均得点 60.00 成功 1/2 最低得点 0" in output
    assert "2位 TeamB 合計得点 110 平均得点 55.00 成功 2/2 最低得点 50" in output

    assert (
        competition.main(
            competition.parse_args(["rank", str(second), str(first), *options])
        )
        == 0
    )
    reordered = capsys.readouterr().out
    assert output == reordered

    assert (
        competition.main(
            competition.parse_args(["rank", str(first), str(second), *options, "TeamC"])
        )
        == 1
    )
    assert "TeamC seed=10" in capsys.readouterr().err
    assert (
        competition.main(
            competition.parse_args(["rank", str(first), str(first), *options])
        )
        == 1
    )
    assert "Duplicate match" in capsys.readouterr().err
