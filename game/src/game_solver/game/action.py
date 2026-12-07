"""1ターンに提出できる操作を定義する。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Rotate:
    """座標 (x, y) のタイルの向きを orientation に設定する。"""

    x: int
    y: int
    orientation: int


@dataclass(frozen=True, slots=True)
class Wait:
    """タイルの向きを変えずに1ターン進める。"""


type Action = Rotate | Wait
