"""複数の提出ファイルを同じ seed 群で採点し、記録を作成する。"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from .codec import ActionCodec
from .game import GameBase
from .official_match import run_official_match
from .records import MatchRecord, MatchRecords
from .solver import SolverBase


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
) -> MatchRecords:
    """各提出ファイルを同じ seed 群で採点する。"""

    shared_seeds = tuple(seeds)
    records = MatchRecords()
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
            records.append(
                MatchRecord(
                    name=None,
                    path=resolved,
                    seed=seed,
                    status=result.status,
                    elapsed_sec=result.elapsed_sec,
                    score=result.score,
                    error=result.error,
                )
            )

    return records
