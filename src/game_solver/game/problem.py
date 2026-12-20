"""開始時に公開する固定の問題情報を定義する。"""

from __future__ import annotations

from dataclasses import dataclass, field

from .wire import WireMask, is_wire_mask


@dataclass(frozen=True, slots=True)
class PowerPlant:
    """隣接する配線の接続口から送電する発電所。"""


@dataclass(frozen=True, slots=True)
class Wire:
    """初期の接続口を4ビットのマスクで表す配線。"""

    initial_mask: WireMask


@dataclass(frozen=True, slots=True)
class Facility:
    """発電所から通電したターンに基本点を得る通常施設。"""

    points: int


@dataclass(frozen=True, slots=True)
class BatteryFacility:
    """停電中も蓄電残量を消費して基本点を得る施設。"""

    points: int
    capacity: int


@dataclass(frozen=True, slots=True)
class EmergencyFacility:
    """期限当日までの初回通電で復旧ボーナスを得る施設。"""

    points: int
    deadline: int
    bonus: int


type Cell = PowerPlant | Wire | Facility | BatteryFacility | EmergencyFacility | None


@dataclass(frozen=True, slots=True)
class Problem:
    """行優先の初期盤面と総ターン数を保持する。

    空白は None で表す。特殊施設の座標は (x, y) で、
    各種類の行優先順が State 側の添字と対応する。
    """

    board: tuple[tuple[Cell, ...], ...]
    """初期盤面の行優先の2次元タプル。"""
    turn_limit: int
    """ゲームの総ターン数。"""
    width: int = field(init=False)
    """盤面の幅。"""
    height: int = field(init=False)
    """盤面の高さ。"""
    battery_positions: tuple[tuple[int, int], ...] = field(init=False)
    """蓄電施設の座標の行優先順。"""
    emergency_positions: tuple[tuple[int, int], ...] = field(init=False)
    """緊急施設の座標の行優先順。"""

    def __post_init__(self) -> None:
        """固定データを検証し、状態の添字に対応する座標を求める。

        ゲームルールに基づいた固定データの整合性の検証を担当する。
        競技用盤面としての適格性（盤面サイズ、施設構成、回転可能な配線、構造的な復旧可能性など）やゲーム性・難易度などについては検証対象外である。
        """

        board = tuple(tuple(row) for row in self.board)

        if not board or not board[0] or any(len(row) != len(board[0]) for row in board):
            raise ValueError("Board must be a nonempty rectangle")

        _validate_int(self.turn_limit, "turn_limit", minimum=1)

        plants = 0
        facility_count = 0
        batteries: list[tuple[int, int]] = []
        emergencies: list[tuple[int, int]] = []

        for y, row in enumerate(board):
            for x, cell in enumerate(row):
                location_text = f"({x}, {y})"

                match cell:
                    case PowerPlant():
                        plants += 1

                    case Wire(initial_mask=mask):
                        if type(mask) is not int or not is_wire_mask(mask):
                            raise ValueError(
                                f"Wire at {location_text}: unsupported wire mask"
                            )

                    case Facility(points=points):
                        _validate_int(
                            points,
                            f"Facility at {location_text}: points",
                            minimum=1,
                        )

                        facility_count += 1

                    case BatteryFacility(points=points, capacity=capacity):
                        _validate_int(
                            points,
                            f"BatteryFacility at {location_text}: points",
                            minimum=1,
                        )
                        _validate_int(
                            capacity,
                            f"BatteryFacility at {location_text}: capacity",
                            minimum=1,
                            maximum=255,
                        )

                        facility_count += 1
                        batteries.append((x, y))

                    case EmergencyFacility(
                        points=points,
                        deadline=deadline,
                        bonus=bonus,
                    ):
                        _validate_int(
                            points,
                            f"EmergencyFacility at {location_text}: points",
                            minimum=1,
                        )
                        _validate_int(
                            deadline,
                            f"EmergencyFacility at {location_text}: deadline",
                            minimum=1,
                            maximum=self.turn_limit,
                        )
                        _validate_int(
                            bonus,
                            f"EmergencyFacility at {location_text}: bonus",
                            minimum=1,
                        )

                        facility_count += 1
                        emergencies.append((x, y))

                    case None:
                        pass

                    case _:
                        raise ValueError(f"Unsupported board cell at {location_text}")

        if plants == 0:
            raise ValueError("Board must contain at least one power plant")

        if facility_count == 0:
            raise ValueError("Board must contain at least one facility")

        object.__setattr__(self, "board", board)
        object.__setattr__(self, "width", len(board[0]))
        object.__setattr__(self, "height", len(board))
        object.__setattr__(self, "battery_positions", tuple(batteries))
        object.__setattr__(self, "emergency_positions", tuple(emergencies))

    def visualize(self) -> str:
        """初期盤面と施設の設定をテキストで返す。"""

        from ._board_text import render_problem

        return render_problem(self)


def _validate_int(
    value: int,
    name: str,
    *,
    minimum: int = 0,
    maximum: int | None = None,
) -> None:
    """設定値が指定された範囲内の整数であることを検証する。"""

    if type(value) is not int:
        raise ValueError(f"{name} must be an integer")

    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}")

    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be <= {maximum}")
