"""ゲームの具体的なルールに依存しない競技インターフェース。"""

from .game import GameBase
from .solver import SolverBase

__all__ = [
    "GameBase",
    "SolverBase",
]
