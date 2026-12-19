"""複数の提出ファイルを同じ seed 群で採点し、結果を集計する。"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, median

from .codec import ActionCodec
from .game import GameBase
from .official_match import OfficialMatchResult, run_official_match
from .solver import SolverBase


@dataclass(frozen=True, slots=True)
class ArenaRow[ProblemT, ActionT]:
    """提出ファイル、盤面生成に使った seed、一試合の結果。"""

    solver: Path
    seed: int
    result: OfficialMatchResult[ProblemT, ActionT]


def run_arena[ProblemT, ActionT](
    game: GameBase[ProblemT, ActionT],
    paths: Iterable[Path],
    seeds: Iterable[int],
    time_limit: float,
    *,
    solver_type: type[SolverBase[ProblemT, ActionT]],
    codec: ActionCodec[ActionT],
    setup_limit: float,
    watchdog_grace: float,
) -> ArenaResult[ProblemT, ActionT]:
    """各提出ファイルを同じ seed 群で採点する。"""

    shared_seeds = tuple(seeds)
    rows: list[ArenaRow[ProblemT, ActionT]] = []
    for path in paths:
        resolved = path.resolve()
        for seed in shared_seeds:
            result = run_official_match(
                game,
                resolved,
                seed,
                time_limit,
                solver_type=solver_type,
                codec=codec,
                setup_limit=setup_limit,
                watchdog_grace=watchdog_grace,
            )
            rows.append(ArenaRow(resolved, seed, result))

    return ArenaResult(tuple(rows))


@dataclass(frozen=True, slots=True)
class SolverSummary:
    """提出ファイルごとの対戦統計。"""

    path: Path
    successful_games: int
    total_games: int
    mean_elapsed_sec: float | None
    mean_score: float | None
    median_score: float | None
    min_score: int | None
    max_score: int | None

    def __str__(self) -> str:
        """対戦統計を端末表示用の1行に整形する。"""

        summary = f"{self.path} 成功 {self.successful_games}/{self.total_games}"
        if self.mean_elapsed_sec is not None:
            summary += f" 平均解答時間 {self.mean_elapsed_sec:.3f} 秒"
        if self.mean_score is not None:
            summary += (
                f" 平均得点 {self.mean_score:.2f}"
                f" 中央値 {self.median_score:.2f}"
                f" 最低 {self.min_score}"
                f" 最高 {self.max_score}"
            )

        return summary


@dataclass(frozen=True, slots=True)
class ArenaResult[ProblemT, ActionT]:
    """提出ファイルと seed ごとの試合結果を実行順に保持する。"""

    rows: tuple[ArenaRow[ProblemT, ActionT], ...]

    def summarize_results(self) -> list[SolverSummary]:
        """ファイルごとに、取得できた時間と成功時の得点を集計する。"""

        by_solver: dict[Path, list[OfficialMatchResult[ProblemT, ActionT]]] = {}
        for row in self.rows:
            by_solver.setdefault(row.solver, []).append(row.result)

        summaries: list[SolverSummary] = []
        for path, results in by_solver.items():
            scores = [row.score for row in results if row.score is not None]
            times = [row.elapsed_sec for row in results if row.elapsed_sec is not None]
            summaries.append(
                SolverSummary(
                    path=path,
                    successful_games=len(scores),
                    total_games=len(results),
                    mean_elapsed_sec=mean(times) if times else None,
                    mean_score=mean(scores) if scores else None,
                    median_score=median(scores) if scores else None,
                    min_score=min(scores) if scores else None,
                    max_score=max(scores) if scores else None,
                )
            )
        return summaries

    def write_results_csv(self, path: Path) -> None:
        """seed ごとの対戦結果を CSV に書き出す。"""

        with path.open("w", newline="", encoding="utf-8") as output:
            writer = csv.writer(output)
            writer.writerow(
                ("solver", "seed", "status", "elapsed_sec", "score", "error")
            )
            writer.writerows(
                (
                    row.solver,
                    row.seed,
                    row.result.status,
                    row.result.elapsed_sec,
                    row.result.score,
                    row.result.error,
                )
                for row in self.rows
            )
