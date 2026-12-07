"""ゲームの具体的なルールに依存しない競技インターフェース。"""

from .game import GameBase
from .session import GameSessionBase
from .solver import SolverBase

__all__ = [
    "GameBase",
    "GameSessionBase",
    "SolverBase",
]
