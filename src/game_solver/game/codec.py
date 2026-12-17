"""配線ゲームの操作をプロセス間で受け渡す。"""

from __future__ import annotations

from game_solver.core.codec import JsonValue

from .action import Action, Rotate, Wait


class WiringActionCodec:
    """回転と待機を JSON の配列に変換する。"""

    def encode(self, action: Action) -> JsonValue:
        """配線ゲームの操作を JSON の配列に変換する。"""

        if type(action) is Wait:
            return ["wait"]
        if type(action) is Rotate and all(
            type(value) is int for value in (action.x, action.y, action.orientation)
        ):
            return ["rotate", action.x, action.y, action.orientation]
        raise ValueError("The solver returned an unsupported action")

    def decode(self, value: object) -> Action:
        """JSON の配列を検証し、回転または待機に戻す。"""

        match value:
            case ["wait"]:
                return Wait()
            case ["rotate", int(x), int(y), int(orientation)] if all(
                type(number) is int for number in (x, y, orientation)
            ):
                return Rotate(x, y, orientation)
            case _:
                raise ValueError("The solver returned an unsupported action")
