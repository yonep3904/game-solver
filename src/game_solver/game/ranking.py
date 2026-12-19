"""配線ゲームの対戦記録から競技順位を計算する。"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from itertools import groupby
from random import Random

from game_solver.core.records import MatchRecords, SolverGrouping, SolverIdentifier

from .constants import RANKING_SEED


@dataclass(frozen=True, slots=True)
class RankedSolver:
    """順位と順位決定に使用した評価値を保持する。"""

    rank: int
    solver: SolverIdentifier
    total_score: int
    successful_games: int
    total_games: int
    min_score: int
    lottery_order: int | None

    @property
    def mean_score(self) -> float:
        """失敗試合を0点として含めた全試合の平均得点を返す。"""

        return self.total_score / self.total_games

    def __str__(self) -> str:
        """順位と判定に用いた評価値を端末表示用に整形する。"""

        summary = (
            f"{self.rank}位 {self.solver} 合計得点 {self.total_score}"
            f" 平均得点 {self.mean_score:.2f}"
            f" 成功 {self.successful_games}/{self.total_games}"
            f" 最低得点 {self.min_score}"
        )
        if self.lottery_order is not None:
            summary += f" 抽選順 {self.lottery_order}"

        return summary


def rank_solvers(
    records: MatchRecords,
    *,
    expected_solvers: Iterable[SolverIdentifier],
    expected_seeds: Iterable[int],
    group_by: SolverGrouping = "path",
) -> list[RankedSolver]:
    """予定された全試合を検証し、合計得点・成功数・最低得点・抽選で順位を決める。

    失敗試合は0点とする。各評価値が同じソルバーは識別子順に整列してから
    固定 seed の乱数生成器で抽選する。
    """

    solvers = tuple(expected_solvers)
    seeds = tuple(expected_seeds)

    validated = MatchRecords(
        records,
        require_name=group_by == "name",
        group_by=group_by,
    )
    validated.validate_complete(expected_solvers=solvers, expected_seeds=seeds)

    # ソルバ: (合計得点, 成功試合数, 最低得点) の辞書を作る
    evaluations: dict[SolverIdentifier, tuple[int, int, int]] = {}
    for solver, rows in validated.group_by_solver().items():
        scores = [record.score if record.score is not None else 0 for record in rows]
        successful_games = sum(record.status == "ok" for record in rows)
        evaluations[solver] = (sum(scores), successful_games, min(scores))

    # 安定ソートで同評価のソルバーを識別子順に並べ、入力や結合の順序から独立させる
    ordered = sorted(solvers, key=str)
    ordered.sort(key=evaluations.__getitem__, reverse=True)

    rng = Random(RANKING_SEED)
    rankings: list[RankedSolver] = []

    for (total_score, successful_games, min_score), group in groupby(
        ordered, key=evaluations.__getitem__
    ):
        tied = list(group)
        if len(tied) > 1:
            rng.shuffle(tied)

        for position, solver in enumerate(tied, start=1):
            rankings.append(
                RankedSolver(
                    rank=len(rankings) + 1,
                    solver=solver,
                    total_score=total_score,
                    successful_games=successful_games,
                    total_games=len(seeds),
                    min_score=min_score,
                    lottery_order=position if len(tied) > 1 else None,
                )
            )

    return rankings
