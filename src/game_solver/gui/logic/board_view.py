"""描画が参照する盤面情報と、手動操作の得点見込み。"""

from collections.abc import Mapping
from dataclasses import dataclass

from game_solver.game import Problem, State
from game_solver.game.wire import WireMask

from .board_analysis import BoardAnalysis, PowerDiff


@dataclass(frozen=True)
class WirePose:
    """配線の基準マスクと、そこから時計回りに回す表示角度。"""

    mask: WireMask
    clockwise_degrees: float = 0


@dataclass(frozen=True)
class BatteryDisplay:
    """表示対象の変化前後における蓄電残量。"""

    before: int
    after: int


@dataclass(frozen=True)
class EmergencyDisplay:
    """ボーナス獲得可能な残りターン数と、この手での獲得有無。"""

    before: int
    after: int
    awarded: bool


@dataclass(frozen=True)
class BoardView:
    """一フレームの盤面描画に必要な、公式状態と補間済みの表示情報。"""

    power_diff: PowerDiff
    preview_position: tuple[int, int] | None
    cursor_position: tuple[int, int] | None
    action_position: tuple[int, int] | None
    is_preview: bool

    _before: State
    _after: State
    _battery_slots: Mapping[tuple[int, int], int]
    _emergency_slots: Mapping[tuple[int, int], int]
    _rotating_wires: Mapping[tuple[int, int], WirePose]

    def wire_at(self, x: int, y: int) -> WirePose:
        """盤内の指定マスに描く配線のマスクと角度を返す。"""

        pose = self._rotating_wires.get((x, y))
        if pose is None:
            return WirePose(self.wire_mask_at(x, y))

        return pose

    # TODO: 描画側が本当に必要なのか検討
    def wire_mask_at(self, x: int, y: int) -> WireMask:
        """盤内の指定マスの、表示対象状態における接続口を返す。"""

        return self._after.wire_masks[y * len(self.power_diff[y]) + x]

    def battery_at(self, x: int, y: int) -> BatteryDisplay:
        """指定座標の蓄電残量を返す。蓄電施設以外の残量は 0。"""

        slot = self._battery_slots.get((x, y))
        if slot is None:
            return BatteryDisplay(0, 0)

        return BatteryDisplay(
            self._before.battery_charge[slot], self._after.battery_charge[slot]
        )

    def emergency_at(self, x: int, y: int, deadline: int) -> EmergencyDisplay:
        """指定座標のボーナス情報を返す。獲得済み・期限切れの残りは 0。"""

        slot = self._emergency_slots.get((x, y))
        if slot is None:
            return EmergencyDisplay(0, 0, False)

        before = self._before
        after = self._after
        remaining_before = (
            0 if before.emergency_ever_powered[slot] else max(0, deadline - before.turn)
        )
        remaining_after = (
            0 if after.emergency_ever_powered[slot] else max(0, deadline - after.turn)
        )
        awarded = bool(
            remaining_before
            and after.turn <= deadline
            and after.emergency_ever_powered[slot]
        )
        return EmergencyDisplay(remaining_before, remaining_after, awarded)


class BoardViewFactory:
    """公式状態から盤面描画用の表示情報を作る。"""

    def __init__(self, analysis: BoardAnalysis) -> None:
        """同じ問題の通電判定キャッシュと施設ごとの状態の位置を共有する。"""

        self._analysis = analysis
        self._battery_slots = {
            pos: slot for slot, pos in enumerate(self.problem.battery_positions)
        }
        self._emergency_slots = {
            pos: slot for slot, pos in enumerate(self.problem.emergency_positions)
        }

    @property
    def problem(self) -> Problem:
        """表示情報の生成対象となる固定の問題を返す。"""

        return self._analysis.problem

    def build(
        self,
        before: State,
        after: State,
        *,
        preview_position: tuple[int, int] | None = None,
        cursor_position: tuple[int, int] | None = None,
        action_position: tuple[int, int] | None = None,
        is_preview: bool = False,
        rotating_wires: Mapping[tuple[int, int], WirePose] | None = None,
    ) -> BoardView:
        """前後の状態差分と任意の描画情報から、一フレームの表示状態を作る。"""

        return BoardView(
            power_diff=self._analysis.power_diff(before, after),
            preview_position=preview_position,
            cursor_position=cursor_position,
            action_position=action_position,
            is_preview=is_preview,
            _before=before,
            _after=after,
            _battery_slots=self._battery_slots,
            _emergency_slots=self._emergency_slots,
            _rotating_wires=rotating_wires if rotating_wires is not None else {},
        )

    def snapshot(
        self, state: State, *, action_position: tuple[int, int] | None = None
    ) -> BoardView:
        """確定状態を、回転・通電の変化を伴わない静的な盤面として返す。"""

        return self.build(state, state, action_position=action_position)


@dataclass(frozen=True)
class ScorePreview:
    """現在の確定状態から待機または選択中の回転で得られる点数。"""

    wait_gain: int
    rotation_gain: int | None

    @property
    def gain_over_wait(self) -> int | None:
        """回転による加点と待機による加点の差を返す。未選択時は None。"""

        if self.rotation_gain is None:
            return None

        return self.rotation_gain - self.wait_gain
