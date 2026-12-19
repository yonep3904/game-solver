"""公式戦の記録の検証・結合と CSV 入出力を検査する。"""

from pathlib import Path

import pytest

from game_solver.core import MatchRecord, MatchRecords


def test_merge_validates_all_records_before_mutation() -> None:
    """左辺の設定で名前と重複を検証し、失敗時には記録を保持する。"""

    first = MatchRecord("TeamA", Path("machine1/a.py"), 1, "ok", 1.0, 0)
    second = MatchRecord("TeamA", Path("machine2/a.py"), 2, "timeout", None, None)
    duplicate = MatchRecord("TeamA", Path("machine2/a.py"), 1, "ok", 1.5, 3)
    unnamed = MatchRecord(None, Path("b.py"), 1, "ok", 1.0, 1)
    records = MatchRecords(
        [first], require_name=True, allow_duplicates=False, group_by="name"
    )

    with pytest.raises(ValueError, match="Duplicate match"):
        records += MatchRecords([second, duplicate])
    assert list(records) == [first]
    with pytest.raises(ValueError, match="Missing solver name"):
        records.append(unnamed)

    merged = records + MatchRecords([second])
    assert list(records) == [first]
    assert merged.group_by_solver() == {"TeamA": [first, second]}
    assert list(
        merged.sorted_by(lambda record: (record.seed, record.path), reverse=True)
    ) == [second, first]
    (summary,) = merged.summarize()
    assert summary.status_counts == {"ok": 1, "timeout": 1}
    assert summary.failed_games == 1
    assert summary.mean_score == 0

    local = MatchRecords([first, duplicate, unnamed, first])
    assert len(local) == 4
    assert len(local.group_by_solver()) == 3


def test_csv_round_trip_and_append(tmp_path: Path) -> None:
    """欠損・0点・複数行のエラーを保持してヘッダーなしで結果を追記する。"""

    first = MatchRecord("TeamA", Path("a.py"), 1, "ok", 0.0, 0)
    second = MatchRecord(
        "TeamA", Path("a.py"), 2, "solver_error", None, None, "a, b\nerror"
    )
    path = tmp_path / "results.csv"
    MatchRecords([first]).to_csv(path, append=True)
    # 最終行に改行がない CSV も正しく追記できる。
    path.write_bytes(path.read_bytes().rstrip(b"\r\n"))
    MatchRecords([second]).to_csv(path, append=True)
    assert list(MatchRecords.from_csv(path)) == [first, second]

    before = path.read_bytes()
    with pytest.raises(ValueError, match="Duplicate match"):
        MatchRecords([first], allow_duplicates=False).to_csv(path, append=True)
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    "row",
    [
        "TeamA,a.py,1,unknown,1,0,",
        "TeamA,a.py,1,ok,nan,0,",
        "TeamA,a.py,1,ok,1,,",
        "TeamA,a.py,1,timeout,,0,",
        "TeamA,,1,ok,1,0,",
        "TeamA,a.py,1,ok,1,0",
    ],
)
def test_csv_rejects_invalid_records(tmp_path: Path, row: str) -> None:
    """不正な列、ステータス、数値、得点の記録を拒否する。"""

    path = tmp_path / "invalid.csv"
    path.write_text(
        "name,path,seed,status,elapsed_sec,score,error\n" + row, encoding="utf-8"
    )
    with pytest.raises(ValueError):
        MatchRecords.from_csv(path)


def test_csv_rejects_invalid_header(tmp_path: Path) -> None:
    """異なる列構成の CSV の読み込みと追記を拒否する。"""

    path = tmp_path / "invalid.csv"
    original = "name,path,seed\nTeamA,a.py,1\n"
    path.write_text(original, encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid CSV header"):
        MatchRecords.from_csv(path)
    with pytest.raises(ValueError, match="Invalid CSV header"):
        MatchRecords().to_csv(path, append=True)
    assert path.read_text(encoding="utf-8") == original


def test_validate_complete_uses_configured_solver_identity() -> None:
    """異なるパスの同一チームについて失敗試合も含めて完全性を検証する。"""

    first = MatchRecord("TeamA", Path("machine1/a.py"), 0, "ok", 1.0, 10)
    second = MatchRecord("TeamA", Path("machine2/a.py"), 1, "timeout", None, None)
    records = MatchRecords([first, second], group_by="name")

    records.validate_complete(expected_solvers=["TeamA"], expected_seeds=[0, 1])
    with pytest.raises(ValueError, match="Missing matches: TeamB seed=0, TeamB seed=1"):
        records.validate_complete(
            expected_solvers=["TeamA", "TeamB"], expected_seeds=[0, 1]
        )
    with pytest.raises(ValueError, match="Unexpected matches: TeamA seed=1"):
        records.validate_complete(expected_solvers=["TeamA"], expected_seeds=[0])

    records.append(first)
    with pytest.raises(ValueError, match="Duplicate match: TeamA seed=0"):
        records.validate_complete(expected_solvers=["TeamA"], expected_seeds=[0, 1])
    assert list(records) == [first, second, first]


@pytest.mark.parametrize(
    ("solvers", "seeds", "message"),
    [
        ([], [0], "At least one solver"),
        (["TeamA"], [], "At least one seed"),
        (["TeamA", "TeamA"], [0], "Duplicate expected solver or seed"),
        (["TeamA"], [0, 0], "Duplicate expected solver or seed"),
    ],
)
def test_validate_complete_rejects_invalid_schedule(
    solvers: list[str], seeds: list[int], message: str
) -> None:
    """空や重複を含む試合予定を拒否する。"""

    with pytest.raises(ValueError, match=message):
        MatchRecords(group_by="name").validate_complete(
            expected_solvers=solvers, expected_seeds=seeds
        )
