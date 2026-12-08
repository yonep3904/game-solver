"""公式エンジンが扱う探索用の状態を定義する。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class State:
    """配線の向き、蓄電残量、初回通電の記録、経過ターン、累積得点を表す。

    公式エンジンの初期化と状態遷移で作られ、構築時の再検証は行わない。
    """

    wire_masks: bytes
    """行優先の接続マスク。配線のないマスは 0。"""

    battery_charge: bytes
    """蓄電施設ごとの、得点処理後に持ち越す残量。最大値は 255。"""

    emergency_ever_powered: bytes
    """緊急施設ごとの、得点処理で一度でも通電したかを示す 0 または 1。"""

    turn: int
    """得点処理まで完了したターン数。"""

    total_score: int
    """完了したターンの累積得点。"""
