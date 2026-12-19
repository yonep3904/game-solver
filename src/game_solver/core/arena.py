"""複数の提出ファイルを同じ seed 群で採点し、記録を作成する。"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

from .codec import Codec
from .game import GameBase
from .official_match import run_official_match
from .records import MatchRecord, MatchRecords
from .solver import SolverBase, read_solver_name


def iter_matches[ProblemT, ActionT](
    game: GameBase[ProblemT, ActionT],
    paths: Iterable[Path],
    seeds: Iterable[int],
    time_limit: float,
    *,
    solver_type: type[SolverBase[ProblemT, ActionT]],
    action_codec: Codec[ActionT],
    setup_limit: float,
    watchdog_grace: float,
    should_skip: Callable[[str | None, Path, int], bool] | None = None,
) -> Iterator[MatchRecord]:
    """各提出ファイルを同じ seed 群で採点し、試合ごとに記録を返す。

    should_skip にはチーム名・解決済みパス・seed を渡す。
    True が返された組み合わせは実行しない。
    """

    entries: list[tuple[str | None, Path]] = []
    for path in paths:
        resolved = path.resolve()
        try:
            name = read_solver_name(resolved)
        except (OSError, SyntaxError, UnicodeError):
            # 開発用対戦では読み込み・構文エラーも公式戦の結果として記録する
            name = None

        entries.append((name, resolved))

    for seed in seeds:
        for name, resolved in entries:
            if should_skip is not None and should_skip(name, resolved, seed):
                continue

            result = run_official_match(
                game,
                resolved,
                seed,
                time_limit,
                solver_type=solver_type,
                action_codec=action_codec,
                setup_limit=setup_limit,
                watchdog_grace=watchdog_grace,
            )
            yield MatchRecord(
                name=name,
                path=resolved,
                seed=seed,
                status=result.status,
                elapsed_sec=result.elapsed_sec,
                score=result.score,
                error=result.error,
            )


def run_arena[ProblemT, ActionT](
    game: GameBase[ProblemT, ActionT],
    paths: Iterable[Path],
    seeds: Iterable[int],
    time_limit: float,
    *,
    solver_type: type[SolverBase[ProblemT, ActionT]],
    action_codec: Codec[ActionT],
    setup_limit: float,
    watchdog_grace: float,
    should_skip: Callable[[str | None, Path, int], bool] | None = None,
) -> MatchRecords:
    """各提出ファイルを同じ seed 群で採点し、記録をまとめて返す。"""

    return MatchRecords(
        iter_matches(
            game,
            paths,
            seeds,
            time_limit,
            solver_type=solver_type,
            action_codec=action_codec,
            setup_limit=setup_limit,
            watchdog_grace=watchdog_grace,
            should_skip=should_skip,
        )
    )
