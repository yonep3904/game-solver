"""ゲームの具体的なルールに依存しない競技インターフェース。"""

from .arena import ArenaResult, SolverSummary, run_arena, run_match
from .game import GameBase
from .match import MatchResult
from .session import GameSessionBase, TurnTransition
from .solver import SolverBase

__all__ = [
    "ArenaResult",
    "GameBase",
    "GameSessionBase",
    "MatchResult",
    "SolverBase",
    "SolverSummary",
    "TurnTransition",
    "run_arena",
    "run_match",
]
