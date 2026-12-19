"""公式戦の記録を保持し、CSV 入出力と汎用的な集計を行う。"""

from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from statistics import mean, median
from typing import Final, Literal, Protocol, Self, cast

from .official_match import OfficialMatchStatus

type SolverIdentifier = str | Path
type SolverGrouping = Literal["name", "path"]

_CSV_COLUMNS: Final = (
    "name",
    "path",
    "seed",
    "status",
    "elapsed_sec",
    "score",
    "error",
)
_STATUSES: Final[tuple[OfficialMatchStatus, ...]] = (
    "ok",
    "solver_error",
    "invalid_actions",
    "timeout",
    "setup_error",
    "setup_timeout",
)


@dataclass(frozen=True, slots=True)
class MatchRecord:
    """1回の公式戦について保存・集計に必要な情報を保持する。"""

    name: str | None
    path: Path
    seed: int
    status: OfficialMatchStatus
    elapsed_sec: float | None
    score: int | None
    error: str = ""


@dataclass(frozen=True, slots=True)
class SolverSummary:
    """ソルバーごとの対戦統計。"""

    solver: SolverIdentifier
    successful_games: int
    total_games: int
    status_counts: dict[OfficialMatchStatus, int]
    mean_elapsed_sec: float | None
    mean_score: float | None
    median_score: float | None
    min_score: int | None
    max_score: int | None

    @property
    def failed_games(self) -> int:
        """採点に失敗した試合数を返す。"""

        return self.total_games - self.successful_games

    def __str__(self) -> str:
        """対戦統計を端末表示用の1行に整形する。"""

        summary = f"{self.solver} 成功 {self.successful_games}/{self.total_games}"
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


class _Sortable(Protocol):
    """昇順に比較できるソートキー。"""

    def __lt__(self, other: Self, /) -> bool:
        """自身が比較対象より小さいかを返す。"""
        ...


class MatchRecords:
    """検証設定に従って公式戦の記録を追加・集計するコンテナ。"""

    def __init__(
        self,
        records: Iterable[MatchRecord] = (),
        *,
        require_name: bool = False,
        allow_duplicates: bool = True,
        group_by: SolverGrouping = "path",
    ) -> None:
        """初期記録と名前・重複の検証設定、ソルバーの識別単位を指定する。"""

        self._require_name = require_name
        self._allow_duplicates = allow_duplicates
        self._group_by: SolverGrouping = group_by

        self._records: list[MatchRecord] = []
        self._keys: set[tuple[SolverIdentifier, int]] = set()
        self.extend(records)

    def _solver_identifier(self, record: MatchRecord) -> SolverIdentifier:
        """設定に応じて名前またはパスを識別子とし、名前の欠損時はパスを使う。"""

        if self._group_by == "name" and record.name is not None:
            return record.name

        return record.path

    def _validate_record(self, record: MatchRecord) -> None:
        """名前と試合結果の整合性を検証する。"""

        if self._require_name and not (record.name and record.name.strip()):
            raise ValueError(f"Missing solver name: {record.path}")
        if record.status not in _STATUSES:
            raise ValueError(f"Unknown match status: {record.status}")
        if (record.status == "ok") != (record.score is not None):
            raise ValueError("Score must be present only for successful matches")
        elapsed = record.elapsed_sec
        if elapsed is not None and (not isfinite(elapsed) or elapsed < 0):
            raise ValueError("Elapsed time must be nonnegative and finite")

    def append(self, record: MatchRecord) -> None:
        """検証した記録を1件追加する。"""

        self.extend((record,))

    def extend(self, records: Iterable[MatchRecord]) -> None:
        """全記録を検証してからまとめて追加する。"""

        pending = list(records)
        keys: set[tuple[SolverIdentifier, int]] = set()
        for record in pending:
            self._validate_record(record)
            if not self._allow_duplicates:
                key = (self._solver_identifier(record), record.seed)
                if key in self._keys or key in keys:
                    raise ValueError(f"Duplicate match: {key[0]} seed={key[1]}")
                keys.add(key)

        # 検証に失敗した場合は既存の記録と識別子を変更しない
        self._records.extend(pending)
        self._keys.update(keys)

    def __add__(self, other: MatchRecords) -> MatchRecords:
        """左辺の検証・集計設定を引き継いで新しい記録集合を返す。"""

        result = MatchRecords(
            self,
            require_name=self._require_name,
            allow_duplicates=self._allow_duplicates,
            group_by=self._group_by,
        )
        result.extend(other)
        return result

    def __iadd__(self, other: MatchRecords) -> MatchRecords:
        """現在の記録集合に右辺の記録を追加する。"""

        self.extend(other)
        return self

    def __iter__(self) -> Iterator[MatchRecord]:
        """記録を追加順に反復する。"""

        return iter(self._records)

    def __len__(self) -> int:
        """記録件数を返す。"""

        return len(self._records)

    def sorted_by[KeyT: _Sortable](
        self, key: Callable[[MatchRecord], KeyT], *, reverse: bool = False
    ) -> Iterator[MatchRecord]:
        """指定キーで整列した記録のイテレータを返す。"""

        return iter(sorted(self._records, key=key, reverse=reverse))

    def group_by_solver(self) -> dict[SolverIdentifier, list[MatchRecord]]:
        """設定された識別単位で記録をグループ化する。"""

        groups: dict[SolverIdentifier, list[MatchRecord]] = {}
        for record in self:
            groups.setdefault(self._solver_identifier(record), []).append(record)
        return groups

    def validate_complete(
        self,
        *,
        expected_solvers: Iterable[SolverIdentifier],
        expected_seeds: Iterable[int],
    ) -> None:
        """予定されたソルバーと seed の全組み合わせが一度ずつ記録されているか検証する。

        コンテナの重複許容設定にかかわらず、欠落・重複・予定外の記録を拒否する。
        ソルバーの識別にはコンストラクタで指定された集計単位を使用する。
        """

        solvers = tuple(expected_solvers)
        seeds = tuple(expected_seeds)

        if not solvers:
            raise ValueError("At least one solver is required")
        if not seeds:
            raise ValueError("At least one seed is required")
        if len(set(solvers)) != len(solvers) or len(set(seeds)) != len(seeds):
            raise ValueError("Duplicate expected solver or seed")

        expected = {(solver, seed) for solver in solvers for seed in seeds}
        actual: set[tuple[SolverIdentifier, int]] = set()

        for record in self:
            key = (self._solver_identifier(record), record.seed)
            if key in actual:
                raise ValueError(f"Duplicate match: {key[0]} seed={key[1]}")
            actual.add(key)

        errors: list[str] = []
        if missing := expected - actual:
            details = ", ".join(
                f"{solver} seed={seed}"
                for solver, seed in sorted(
                    missing, key=lambda pair: (str(pair[0]), pair[1])
                )
            )
            errors.append(f"Missing matches: {details}")
        if unexpected := actual - expected:
            details = ", ".join(
                f"{solver} seed={seed}"
                for solver, seed in sorted(
                    unexpected, key=lambda pair: (str(pair[0]), pair[1])
                )
            )
            errors.append(f"Unexpected matches: {details}")

        if errors:
            raise ValueError("\n".join(errors))

    def summarize(self) -> list[SolverSummary]:
        """ソルバーごとにステータス、計測可能な時間、成功時の得点を集計する。"""

        summaries: list[SolverSummary] = []
        for solver, records in self.group_by_solver().items():
            scores = [record.score for record in records if record.score is not None]
            times = [
                record.elapsed_sec
                for record in records
                if record.elapsed_sec is not None
            ]
            summaries.append(
                SolverSummary(
                    solver=solver,
                    successful_games=len(scores),
                    total_games=len(records),
                    status_counts=dict(Counter(record.status for record in records)),
                    mean_elapsed_sec=mean(times) if times else None,
                    mean_score=mean(scores) if scores else None,
                    median_score=median(scores) if scores else None,
                    min_score=min(scores) if scores else None,
                    max_score=max(scores) if scores else None,
                )
            )
        return summaries

    @classmethod
    def from_csv(
        cls,
        path: Path,
        *,
        require_name: bool = False,
        allow_duplicates: bool = True,
        group_by: SolverGrouping = "path",
    ) -> MatchRecords:
        """CSV を読み込み、指定された設定で記録を検証する。"""

        records = cls(
            require_name=require_name,
            allow_duplicates=allow_duplicates,
            group_by=group_by,
        )
        with path.open(newline="", encoding="utf-8") as source:
            reader = csv.reader(source, strict=True)
            first_row = next(reader, None)
            if first_row is None:
                return records
            if tuple(first_row) != _CSV_COLUMNS:
                raise ValueError(f"Invalid CSV header: {path}")

            for row in reader:
                try:
                    if len(row) != len(_CSV_COLUMNS):
                        raise ValueError("Incorrect number of columns")
                    name, solver_path, seed, status, elapsed, score, error = row
                    if not solver_path.strip():
                        raise ValueError("Missing solver path")
                    if status not in _STATUSES:
                        raise ValueError(f"Unknown match status: {status}")
                    records.append(
                        MatchRecord(
                            name=name.strip() or None,
                            path=Path(solver_path),
                            seed=int(seed),
                            status=cast(OfficialMatchStatus, status),
                            elapsed_sec=float(elapsed) if elapsed else None,
                            score=int(score) if score else None,
                            error=error,
                        )
                    )
                except ValueError as exc:
                    raise ValueError(f"{path}:{reader.line_num}: {exc}") from exc

        return records

    def to_csv(self, path: Path, *, append: bool = False) -> None:
        """記録を CSV に書き込む。追記時は既存の形式と重複を検証する。"""

        has_header = append and path.exists() and path.stat().st_size > 0
        needs_newline = False
        if has_header:
            existing = MatchRecords.from_csv(
                path,
                require_name=self._require_name,
                allow_duplicates=self._allow_duplicates,
                group_by=self._group_by,
            )
            existing.extend(self)

            # 最終行に改行がない CSV にも独立した行として追記する
            with path.open("rb") as source:
                source.seek(-1, 2)
                needs_newline = source.read(1) not in (b"\r", b"\n")

        with path.open("a" if append else "w", newline="", encoding="utf-8") as output:
            writer = csv.writer(output)
            if not has_header:
                writer.writerow(_CSV_COLUMNS)
            elif needs_newline:
                output.write("\r\n")
            writer.writerows(
                (
                    record.name,
                    str(record.path),
                    record.seed,
                    record.status,
                    record.elapsed_sec,
                    record.score,
                    record.error,
                )
                for record in self
            )
