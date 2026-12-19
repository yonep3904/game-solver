"""通電差分と演出時計から Arcade 用の照明状態を組み立てる。"""

from dataclasses import dataclass
from typing import Final

from ..logic import BoardView, EmergencyDisplay, TurnEffects
from ..logic.turn_effects import FADE_SECONDS, POINT_LIFETIME
from .interface import EMERGENCY_COLOR, POWERED_COLOR, RGB, STORED_COLOR

# 演出時の点灯強度
_PREVIEW_INTENSITY: Final = 0.43
_FULL_INTENSITY: Final = 1.0
_BONUS_INTENSITY: Final = 1.35

# 通電直後の点灯強度に関するパラメータ
_ARRIVAL_BOOST: Final = 0.5
_ARRIVAL_BOOST_SECONDS: Final = 0.24


@dataclass(frozen=True)
class TileLight:
    """タイルの発光色と強さ、プレビューでの消灯予定を表す。"""

    color: RGB = POWERED_COLOR
    intensity: float = 0
    losing: bool = False


class Lighting:
    """盤面の通電差分と演出時刻から、描画時の明るさを補間する。"""

    def update(self, board: BoardView, effects: TurnEffects | None) -> None:
        """描画対象の盤面と演出を照明に反映する。"""

        self.board = board
        self.effects = effects

    def charge(self, x: int, y: int) -> int:
        """表示上の蓄電量を返す。

        最後の蓄電加点により残量が0になる場合は、加点イベントが取得できる間、変化前の残量を表示する。
        """

        battery = self.board.battery_at(x, y)

        # 蓄電が残っている or 演出がない 場合は本来の蓄電量を返す
        if battery.after != 0 or self.effects is None:
            return battery.after

        event = self.effects.point_at(x, y)

        # 蓄電加点演出が予定されている場合は表示上の更新を見送る
        return (
            battery.before
            if event is not None and event.award.battery
            else battery.after
        )

    def emergency_remaining(self, x: int, y: int, emergency: EmergencyDisplay) -> int:
        """プレビュー中とボーナス加点演出中は、変化前の残りターン数を返す。"""

        if self.board.is_preview:
            return emergency.before

        if self.effects is not None and emergency.awarded:
            event = self.effects.point_at(x, y)
            if event is not None and self.effects.elapsed < event.at + POINT_LIFETIME:
                return emergency.before

        return emergency.after

    def tile(self, x: int, y: int) -> TileLight:
        """指定マスの現在の色・明るさを返す。"""

        change = self.board.power_diff[y][x]
        battery = self.board.battery_at(x, y)

        is_powered = change.is_powered()
        is_stored = battery.after > 0
        is_active = is_powered or is_stored

        was_powered = change.was_powered()
        was_stored = battery.before > 0
        was_active = was_powered or was_stored

        # プレビュー時
        if self.board.is_preview:
            # 新規通電マス: 通電色で薄く点灯
            if is_powered and not was_powered:
                return TileLight(POWERED_COLOR, _PREVIEW_INTENSITY)

            # 蓄電稼働への移行マス: 蓄電色で薄く点灯
            if not is_powered and is_stored and was_powered:
                return TileLight(STORED_COLOR, _PREVIEW_INTENSITY)

            # 失電マス: 点灯は行わず、別の演出（枠塗り）を行うために losing を立てる
            if not is_active and was_active:
                return TileLight(losing=True)

        # 確定時の演出時
        if self.effects is not None:
            elapsed = self.effects.elapsed
            arrival = self.effects.arrivals.get((x, y))
            event = self.effects.point_at(x, y)

            # 蓄電マスの点灯演出: 蓄電色で点灯
            if event is not None and event.award.battery:
                return TileLight(STORED_COLOR, _FULL_INTENSITY)

            # 通電マスの点灯演出: 伝搬が到達するまで点灯を保留する
            if arrival is not None and elapsed < arrival:
                return TileLight(STORED_COLOR, _FULL_INTENSITY if was_stored else 0)

            # 緊急施設の加点演出: ボーナス色で点灯
            if (
                event is not None
                and event.award.bonus
                and 0 <= elapsed - event.at < POINT_LIFETIME
            ):
                return TileLight(EMERGENCY_COLOR, _BONUS_INTENSITY)

            # 消灯時のフェード演出: 通電色または蓄電色で徐々に暗くなる
            # 回転終了後、FADE_SECONDS 秒かけて強度を0まで線形に減少させる
            if was_active and not is_active:
                fade = max(0, elapsed - self.effects.rotation_delay)
                intensity = _FULL_INTENSITY * max(0, 1 - fade / FADE_SECONDS)
                color = POWERED_COLOR if was_powered else STORED_COLOR

                return TileLight(color, intensity)

            # 通電直後の発光: 通電色で点灯し、徐々に暗くなる
            if arrival is not None:
                boost = max(0, 1 - (elapsed - arrival) / _ARRIVAL_BOOST_SECONDS)
                return TileLight(
                    POWERED_COLOR, _FULL_INTENSITY + _ARRIVAL_BOOST * boost
                )

        # 通常時の通電: 通電色で点灯
        if is_powered:
            return TileLight(POWERED_COLOR, _FULL_INTENSITY)
        # 通常時の蓄電: 蓄電色で点灯
        if is_stored:
            return TileLight(STORED_COLOR, _FULL_INTENSITY)

        # その他: 演出なし
        return TileLight()
