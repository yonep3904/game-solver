"""配線ゲームの順位規則と本戦記録の完全性検証を検査する。"""

from dataclasses import replace
from pathlib import Path

import pytest

from game_solver.core import MatchRecord, MatchRecords
from game_solver.game.ranking import rank_solvers


def test_ranking_uses_scores_successes_minimum_and_reproducible_lottery() -> None:
    """失敗を0点とし、解答時間と入力順に依存せず一意の順位を返す。"""

    scores = {
        "A": (120, None, None),
        "B": (40, 40, 30),
        "C": (55, 55, None),
        "D": (100, 5, 5),
        "E": (40, 30, 40),
        "F": (None, None, None),
        "G": (0, 0, 0),
    }
    records = [
        MatchRecord(
            name,
            Path(f"{name}.py"),
            seed,
            "ok" if score is not None else "timeout",
            1.0,
            score,
        )
        for name, values in scores.items()
        for seed, score in enumerate(values)
    ]
    rankings = rank_solvers(
        MatchRecords(records),
        expected_solvers=scores,
        expected_seeds=range(3),
        group_by="name",
    )

    assert [ranked.rank for ranked in rankings] == list(range(1, 8))
    assert rankings[0].solver == "A"
    assert rankings[0].total_score == 120
    assert rankings[0].mean_score == 40
    assert rankings[0].min_score == 0
    assert rankings[0].successful_games == 1
    assert {ranked.solver for ranked in rankings[1:3]} == {"B", "E"}
    assert [ranked.lottery_order for ranked in rankings[1:3]] == [1, 2]
    assert [ranked.solver for ranked in rankings[3:]] == ["D", "C", "G", "F"]
    assert rankings[-1].total_score == 0
    assert rankings[-1].successful_games == 0
    assert rankings[-1].lottery_order is None

    reordered = [
        replace(record, elapsed_sec=float(index))
        for index, record in enumerate(reversed(records))
    ]
    assert rankings == rank_solvers(
        MatchRecords(reordered),
        expected_solvers=reversed(scores),
        expected_seeds=reversed(range(3)),
        group_by="name",
    )


def test_ranking_by_path_accepts_unnamed_and_same_name_solvers() -> None:
    """参加者向けの順位はチーム名の有無にかかわらずファイル単位で決める。"""

    paths = [Path("a.py"), Path("b.py"), Path("c.py")]
    records = MatchRecords(
        [
            MatchRecord(None, paths[0], 0, "ok", 1.0, 10),
            MatchRecord("TeamA", paths[1], 0, "ok", 1.0, 20),
            MatchRecord("TeamA", paths[2], 0, "ok", 1.0, 30),
        ]
    )
    rankings = rank_solvers(records, expected_solvers=paths, expected_seeds=[0])
    assert [ranked.solver for ranked in rankings] == list(reversed(paths))


def test_ranking_rejects_missing_and_unexpected_matches() -> None:
    """記録が一件もないチームも検出し、予定外の記録を拒否する。"""

    records = MatchRecords(
        [
            MatchRecord("A", Path("a.py"), 0, "ok", 1.0, 10),
            MatchRecord("A", Path("a.py"), 2, "ok", 1.0, 10),
            MatchRecord("C", Path("c.py"), 0, "ok", 1.0, 10),
        ]
    )
    with pytest.raises(ValueError) as exc:
        rank_solvers(
            records, expected_solvers=["A", "B"], expected_seeds=[0, 1], group_by="name"
        )
    message = str(exc.value)
    assert "Missing matches: A seed=1, B seed=0, B seed=1" in message
    assert "Unexpected matches: A seed=2, C seed=0" in message


def test_ranking_rejects_duplicate_matches_and_missing_names() -> None:
    """緩い検証設定の記録でも本戦の順位計算では重複と名前欠落を拒否する。"""

    first = MatchRecord("A", Path("a.py"), 0, "ok", 1.0, 10)
    duplicate = replace(first, path=Path("other_machine/a.py"))
    with pytest.raises(ValueError, match="Duplicate match"):
        rank_solvers(
            MatchRecords([first, duplicate]),
            expected_solvers=["A"],
            expected_seeds=[0],
            group_by="name",
        )
    with pytest.raises(ValueError, match="Missing solver name"):
        rank_solvers(
            MatchRecords([replace(first, name=None)]),
            expected_solvers=["A"],
            expected_seeds=[0],
            group_by="name",
        )
