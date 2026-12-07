"""ゲームの具体的なルールに依存しない競技インターフェース。"""

from .game import GameBase
from .match import ArenaResult, play_match
from .session import GameSessionBase
from .solver import SolverBase

__all__ = [
    "ArenaResult",
    "GameBase",
    "GameSessionBase",
    "SolverBase",
    "play_match",
]
