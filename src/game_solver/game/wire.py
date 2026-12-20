"""配線の接続マスクと回転候補を定義する。各関数には整数を渡す。"""

from __future__ import annotations

from typing import Final

type WireMask = int

UP: Final = 0b0001
RIGHT: Final = 0b0010
DOWN: Final = 0b0100
LEFT: Final = 0b1000

_WIRE_ORIENTATIONS: Final = (
    (UP | DOWN, RIGHT | LEFT),  # 直線型（2種）
    (UP | RIGHT, RIGHT | DOWN, DOWN | LEFT, LEFT | UP),  # L 字型（4種）
    (
        UP | RIGHT | DOWN,
        RIGHT | DOWN | LEFT,
        DOWN | LEFT | UP,
        LEFT | UP | RIGHT,
    ),  # T 字型（4種）
    (UP | RIGHT | DOWN | LEFT,),  # 十字形（1種）
)

# 各マスクについて、同じ形状の向きの候補のタプルを用意
_ORIENTATIONS_BY_MASK: Final = tuple(
    next((shape for shape in _WIRE_ORIENTATIONS if mask in shape), ())
    for mask in range(16)
)


def wire_orientations(mask: WireMask) -> tuple[WireMask, ...]:
    """同じ形状で取りうる向きを返す。不正なマスクの候補は空とする。"""

    if 0 <= mask < len(_ORIENTATIONS_BY_MASK):
        return _ORIENTATIONS_BY_MASK[mask]
    return ()


def is_wire_mask(value: WireMask) -> bool:
    """値が配線として使用できる整数の接続マスクか判定する。"""

    return bool(wire_orientations(value))


def same_wire_shape(first: WireMask, second: WireMask) -> bool:
    """両方が有効な配線で、回転により同じ向きにできるか判定する。"""

    return second in wire_orientations(first)
