"""開始時に公開する固定の問題情報を定義する。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Problem:
    """初期盤面、施設の設定、総ターン数などの固定データ。"""
