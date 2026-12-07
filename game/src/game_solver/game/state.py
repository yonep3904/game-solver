"""公式エンジンが扱う探索用の状態を定義する。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class State:
    """配線の向き、蓄電残量、初回通電の記録、経過ターン、累積得点を表す。"""
