"""ゲームの具体的なルールに依存しない競技インターフェース。"""

from .arena import (
    ArenaFailure,
    ArenaMatchResult,
    ArenaResult,
    ArenaRow,
    SolverSummary,
    run_arena,
    run_match,
)
from .game import GameBase
from .match import MatchResult, evaluate_solver
from .session import GameSessionBase, TurnTransition
from .solver import SolverBase

__all__ = [
    "ArenaFailure",
    "ArenaMatchResult",
    "ArenaResult",
    "ArenaRow",
    "GameBase",
    "GameSessionBase",
    "MatchResult",
    "SolverBase",
    "SolverSummary",
    "TurnTransition",
    "evaluate_solver",
    "run_arena",
    "run_match",
]
