"""回転アニメーションの表示角度を補間する。"""

from typing import Final

from game_solver.game.wire import WireMask

ROTATION_SECONDS: Final = 0.17


class Rotation:
    """配線マスクを基準に、一つのタイルの表示角度を進める。"""

    def __init__(self, mask: WireMask, start: float, target: float) -> None:
        self.mask = mask
        self.start = start
        self.target = target
        self._elapsed = 0

    @property
    def angle(self) -> float:
        """現在の経過時間に対応する補間角度を返す。"""

        # Ease-out cubic（3次関数）
        progress = min(1, self._elapsed / ROTATION_SECONDS)
        return self.target + (self.start - self.target) * (1 - progress) ** 3

    @property
    def elapsed(self) -> float:
        """演出開始から経過した秒数を描画用に返す。"""

        return self._elapsed

    @property
    def remaining(self) -> float:
        """演出が完了するまでの残り秒数を返す。"""

        return max(0, ROTATION_SECONDS - self._elapsed)

    @property
    def finished(self) -> bool:
        """目標角度までの補間が完了したかを返す。"""

        return self.remaining == 0

    def advance(self, dt: float) -> None:
        """経過秒数を加算して回転を進める。"""

        self._elapsed += dt

    def retarget(self, target: float, *, wrap_at: float | None = None) -> None:
        """現在角度から新しい目標への補間を始める。

        旧目標が wrap_at なら、同じ見た目の角度に換算して一周分を戻す。
        """

        self.start = self.angle
        if self.target == wrap_at:
            self.start -= self.target

        self.target = target
        self._elapsed = 0
