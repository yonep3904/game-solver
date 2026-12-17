"""確定時の通電伝搬と加点イベントの時間割。"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from .board_analysis import (
    DIRECTIONS,
    FacilityAward,
    FacilityAwards,
    PowerDistances,
    PowerInflows,
)

# 得点表示の持続時間
POINT_LIFETIME: Final = 0.50
# フェード表示の時間
FADE_SECONDS: Final = 0.24
# 回転終了から最初の加点、または先行演出のない伝搬開始までの待機時間
_POST_ROTATION_DELAY: Final = 0.04
# 消灯や先行する加点がある場合の、回転終了から伝搬開始までの待機時間
_FLOW_DELAY_WITH_EARLY_EFFECTS: Final = 0.29
# 光が一辺を通過する時間と、最長経路を通過する時間の上限
_MAX_EDGE_TRAVEL_SECONDS: Final = 0.085
_MAX_FLOW_TRAVEL_SECONDS: Final = 0.57


@dataclass(frozen=True)
class Pulse:
    """一つの接続辺を光が通過する時間区間。"""

    edge: tuple[tuple[int, int], tuple[int, int]]
    start: float
    end: float


@dataclass(frozen=True)
class PointEvent:
    """施設の加点と、それを表示する時刻。"""

    position: tuple[int, int]
    award: FacilityAward
    at: float
    newly_powered: bool


class TurnEffects:
    """一手分の演出スケジュールと再生位置を管理する。"""

    def __init__(
        self,
        distances: PowerDistances,
        inflows: PowerInflows,
        awards: FacilityAwards,
        rotation_delay: float,
        *,
        has_power_loss: bool,
    ) -> None:
        """伝搬順序と施設の加点を、描画・音声用の時刻に変換する。"""

        self._elapsed = 0.0
        self._shown = 0
        self._rotation_delay = rotation_delay

        # 2次元配列から新規通電マスの座標と深さを列挙する
        depths = {
            (x, y): depth
            for y, row in enumerate(distances)
            for x, depth in enumerate(row)
            if depth > 0
        }

        # 施設の加点を座標付きで列挙する
        located_awards = [
            ((x, y), award)
            for y, row in enumerate(awards)
            for x, award in enumerate(row)
            if award is not None
        ]

        # 回転終了後の伝搬開始までの待機時間を決める
        # 1. 新規通電だけが発生する場合: _POST_ROTATION_DELAY
        # 2. 消灯や先行する加点がある場合: _FLOW_DELAY_WITH_EARLY_EFFECTS
        first = rotation_delay + (
            _FLOW_DELAY_WITH_EARLY_EFFECTS
            if has_power_loss or any(pos not in depths for pos, _ in located_awards)
            else _POST_ROTATION_DELAY
        )

        # 伝搬の最長経路に応じて伝搬速度を決める
        deepest = max(depths.values(), default=1)
        interval = min(_MAX_EDGE_TRAVEL_SECONDS, _MAX_FLOW_TRAVEL_SECONDS / deepest)

        # 到着時間 = 回転終了後の待機時間 + 伝搬間隔 * 深さ
        arrivals = {pos: first + interval * depth for pos, depth in depths.items()}

        pulses = tuple(
            Pulse(((x + dx, y + dy), (x, y)), arrival - interval, arrival)
            for (x, y), arrival in arrivals.items()
            for dx, dy, inlet, _ in DIRECTIONS
            if inflows[y][x] & inlet
        )

        points = tuple(
            sorted(
                (
                    PointEvent(
                        pos,
                        award,
                        arrivals.get(pos, rotation_delay + _POST_ROTATION_DELAY),
                        pos in arrivals,
                    )
                    for pos, award in located_awards
                ),
                key=lambda event: (event.at, event.position),
            )
        )

        # 演出全体の終了時刻は以下のうち最も遅いもの
        # 1. 回転終了後の待機 + フェード表示終了まで
        # 2. 最長経路の伝搬終了 + フェード表示時間終了まで
        # 3. 最後の加点表示の終了時刻
        duration = max(
            rotation_delay + FADE_SECONDS,
            max(arrivals.values(), default=0) + FADE_SECONDS,
            points[-1].at + POINT_LIFETIME if points else 0,
        )

        self._arrivals: Mapping[tuple[int, int], float] = MappingProxyType(arrivals)
        self._pulses = pulses
        self._points = points
        self._points_by_position = {event.position: event for event in points}
        self._duration = duration

    @property
    def arrivals(self) -> Mapping[tuple[int, int], float]:
        """新規通電マスの点灯時刻を読み取り専用で返す。"""

        return self._arrivals

    @property
    def pulses(self) -> tuple[Pulse, ...]:
        """光が各接続辺を通過する時間区間を返す。"""

        return self._pulses

    @property
    def rotation_delay(self) -> float:
        """回転演出が完了する時刻を返す。"""

        return self._rotation_delay

    def point_at(self, x: int, y: int) -> PointEvent | None:
        """指定マスに予定されている加点を、発生時刻に関わらず返す。"""

        return self._points_by_position.get((x, y))

    @property
    def shown_points(self) -> tuple[PointEvent, ...]:
        """発生済みの加点イベントを時刻順に返す。"""

        return self._points[: self._shown]

    @property
    def elapsed(self) -> float:
        """演出開始から経過した秒数を描画用に返す。"""

        return self._elapsed

    @property
    def remaining(self) -> float:
        """演出が完了するまでの残り秒数を返す。"""

        return max(0.0, self._duration - self._elapsed)

    @property
    def finished(self) -> bool:
        """全体の演出が完了したかを返す。"""

        return self._elapsed >= self._duration

    def advance(self, dt: float) -> tuple[PointEvent, ...]:
        """時刻を進め、この更新で新たに発生した加点イベントを返す。"""

        self._elapsed += dt
        start = self._shown

        while (
            self._shown < len(self._points)
            and self._points[self._shown].at <= self._elapsed
        ):
            self._shown += 1

        return self._points[start : self._shown]
