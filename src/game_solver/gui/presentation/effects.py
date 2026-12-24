"""流れる光、施設の復旧パーティクル、加点の表示。"""

from dataclasses import dataclass
from math import cos, sin, tau
from random import Random
from typing import Final

import arcade
from arcade.particles import EmitBurst, Emitter, FadeParticle

from ..logic import PointEvent, TurnEffects
from ..logic.turn_effects import POINT_LIFETIME
from .board import BoardRenderer
from .interface import (
    EFFECT_TEXTURE_COLOR,
    EMERGENCY_COLOR,
    MONO,
    POWERED_COLOR,
    PULSE_HEAD_COLOR,
    RGB,
    STORED_COLOR,
    Labels,
)

# 施設から放出する粒子の見た目、寿命、放出数
_SPARK_TEXTURE_SIZE: Final = 24
_SPARK_SPEED_RANGE: Final = (0.7, 2.4)
_SPARK_LIFETIME_RANGE: Final = (0.20, 0.43)
_SPARK_SCALE_RANGE: Final = (0.28, 0.58)
_SPARK_ALPHA: Final = 230
_SPARK_COUNT: Final = 12
_BONUS_SPARK_COUNT: Final = 19

# 光が一辺を通過する時間を 1 とした残光の長さと、光の線幅・明るさ
_PULSE_FADE_LENGTH: Final = 0.3
_PULSE_FADE_END: Final = 1 + _PULSE_FADE_LENGTH
_PULSE_TAIL_LENGTH: Final = 0.38
_PULSE_LAYERS: Final = ((23, 25), (13, 60), (5, 230))  # 線幅とアルファ
_PULSE_HEAD_RADIUS: Final = 4
_PULSE_HEAD_ALPHA: Final = 245

# 加点テキストの位置、上昇距離、文字サイズ
_POINT_ALPHA: Final = 250
_POINT_BASE_OFFSET: Final = 0.33
_POINT_RISE: Final = 23
_POINT_FONT_SIZE: Final = 16

# スコア欄の加点を配置する候補位置の数と、演出専用の乱数シード
SCORE_GAIN_SLOT_COUNT: Final = 5
_SCORE_GAIN_SEED: Final = 0

# 復旧・ボーナス時に施設から広がる波紋
_RIPPLE_INITIAL_RADIUS: Final = 9
_RIPPLE_GROWTH: Final = 0.62
_RIPPLE_ALPHA_RATIO: Final = 0.60
_RIPPLE_STROKE: Final = 2


def _award_color(event: PointEvent) -> RGB:
    """得点の種類が読み取れる色を返す。"""

    if event.award.bonus:
        return EMERGENCY_COLOR
    return STORED_COLOR if event.award.battery else POWERED_COLOR


def _point_alpha(progress: float) -> int:
    """加点表示の経過割合から文字の不透明度を求める。"""

    return round(_POINT_ALPHA * (1 - progress * progress))


@dataclass(frozen=True)
class ScoreGain:
    """サイドバーに表示する同時刻・同色の加点と、その配置・経過割合。"""

    points: int
    color: RGB
    progress: float
    slot: int
    index: int

    @property
    def alpha(self) -> int:
        """施設マスの加点表示と同じ不透明度を返す。"""

        return _point_alpha(self.progress)


def score_gains(
    turn: TurnEffects | None, *, turn_number: int = 0
) -> tuple[ScoreGain, ...]:
    """加点を時刻・色別にまとめ、表示の開始時に決めた位置を再現する。"""

    if turn is None:
        return ()

    # 同時に発生した同じ色の加点をまとめる。別の時刻の加点は独立して表示する。
    groups: dict[tuple[float, RGB], int] = {}
    for event in turn.shown_points:
        key = event.at, _award_color(event)
        groups[key] = groups.get(key, 0) + event.award.total

    # ターンごとに固定の乱数列を使い、描画頻度に依存せず割り当てを再現する。
    rng = Random(_SCORE_GAIN_SEED + turn_number)
    slots = tuple(range(SCORE_GAIN_SLOT_COUNT))
    active: list[tuple[float, int]] = []
    gains: list[ScoreGain] = []

    for index, ((at, color), points) in enumerate(groups.items()):
        # 加点が発生した時点で表示が終わっている位置を空ける
        active = [
            (start, slot) for start, slot in active if at - start < POINT_LIFETIME
        ]
        occupied = {slot for _, slot in active}
        available = [slot for slot in slots if slot not in occupied]

        # 空きがあれば優先し、全て埋まっている場合は重なりを許容する
        slot = rng.choice(available or slots)
        active.append((at, slot))

        progress = (turn.elapsed - at) / POINT_LIFETIME
        if progress < 1:
            gains.append(ScoreGain(points, color, progress, slot, index))

    return tuple(gains)


class BoardEffects:
    """加点イベントを Arcade の粒子と、配線上の光の尾として再生する。"""

    def __init__(self, board: BoardRenderer) -> None:
        """盤面の座標変換を受け取り、粒子と加点表示の描画資源を用意する。"""

        self.board = board
        self.labels = Labels()
        self._rng = Random()
        self._spark = arcade.make_soft_circle_texture(
            _SPARK_TEXTURE_SIZE, EFFECT_TEXTURE_COLOR
        )
        self._emitters: list[Emitter] = []

    def advance(self, dt: float, events: tuple[PointEvent, ...]) -> None:
        """今回の加点から粒子を生成し、寿命を過ぎた粒子を除く。"""

        for emitter in self._emitters:
            emitter.update(dt)
        self._emitters = [
            emitter for emitter in self._emitters if not emitter.can_reap()
        ]

        # 新規通電またはボーナスの加点に合わせて粒子を出す
        for event in events:
            if event.newly_powered or event.award.bonus:
                self._burst(event)

    def _burst(self, event: PointEvent) -> None:
        """施設中心から発光粒子を放出する。"""

        color = _award_color(event)
        center = self.board.center(*event.position)

        def make_particle(_emitter: Emitter) -> FadeParticle:
            """施設中心からランダムな方向に飛ぶ粒子を一つ作る。"""

            direction = self._rng.uniform(0, tau)
            speed = self._rng.uniform(*_SPARK_SPEED_RANGE)
            particle = FadeParticle(
                self._spark,
                (cos(direction) * speed, sin(direction) * speed),
                lifetime=self._rng.uniform(*_SPARK_LIFETIME_RANGE),
                center_xy=center,
                scale=self._rng.uniform(*_SPARK_SCALE_RANGE),
                start_alpha=_SPARK_ALPHA,
            )
            particle.color = color
            return particle

        count = _BONUS_SPARK_COUNT if event.award.bonus else _SPARK_COUNT
        self._emitters.append(Emitter(center, EmitBurst(count), make_particle))

    def draw(self, turn: TurnEffects | None) -> None:
        """新規通電の残光、粒子、得点を配線盤に重ねる。"""

        if turn is not None:
            self._draw_pulses(turn)
        for emitter in self._emitters:
            emitter.draw()
        if turn is not None:
            self._draw_points(turn)

    def _draw_pulses(self, turn: TurnEffects) -> None:
        """各接続辺に、移動する光の先端と尾を描く。"""

        for pulse in turn.pulses:
            age = (turn.elapsed - pulse.start) / (pulse.end - pulse.start)
            if not 0 <= age < _PULSE_FADE_END:
                continue

            # 先端は到達先で止め、残光が消えるまで尾を前進させる
            (ax, ay), (bx, by) = (self.board.center(*pos) for pos in pulse.edge)
            tail, head = max(0, age - _PULSE_TAIL_LENGTH), min(1, age)
            fade = (
                1 if age <= 1 else max(0, (_PULSE_FADE_END - age) / _PULSE_FADE_LENGTH)
            )
            x1, y1 = ax + (bx - ax) * tail, ay + (by - ay) * tail
            x2, y2 = ax + (bx - ax) * head, ay + (by - ay) * head

            # 太く淡い線から細く明るい線へ重ねて光のにじみを作る
            for width, alpha in _PULSE_LAYERS:
                arcade.draw_line(
                    x1, y1, x2, y2, (*POWERED_COLOR, round(alpha * fade)), width
                )
            arcade.draw_circle_filled(
                x2,
                y2,
                _PULSE_HEAD_RADIUS,
                (*PULSE_HEAD_COLOR, round(_PULSE_HEAD_ALPHA * fade)),
            )

    def _draw_points(self, turn: TurnEffects) -> None:
        """発生済みの加点を、上昇しながら薄くなる文字で描く。"""

        for event in turn.shown_points:
            progress = (turn.elapsed - event.at) / POINT_LIFETIME
            if progress >= 1:
                continue

            color = _award_color(event)
            x, y = self.board.center(*event.position)
            alpha = _point_alpha(progress)

            # 新規通電やボーナスでは、文字に加えて施設から波紋を広げる
            if event.newly_powered or event.award.bonus:
                arcade.draw_circle_outline(
                    x,
                    y,
                    _RIPPLE_INITIAL_RADIUS
                    + progress * self.board.cell_size * _RIPPLE_GROWTH,
                    (*color, round(alpha * _RIPPLE_ALPHA_RATIO)),
                    _RIPPLE_STROKE,
                )

            self.labels.draw(
                f"gain:{event.position}",
                f"+{event.award.total}",
                x,
                y + self.board.cell_size * _POINT_BASE_OFFSET + _POINT_RISE * progress,
                _POINT_FONT_SIZE,
                (*color, alpha),
                font_name=MONO,
                bold=True,
                anchor_x="center",
            )
