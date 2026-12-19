"""ゲームの具体的なルールに依存しない競技インターフェース。"""

from .arena import iter_matches, run_arena
from .game import GameBase
from .match import MatchResult, MatchStatus, run_match
from .official_match import OfficialMatchResult, OfficialMatchStatus, run_official_match
from .records import MatchRecord, MatchRecords, SolverSummary
from .session import GameSessionBase, TurnTransition
from .solver import SolverBase, read_solver_name

__all__ = [
    "GameBase",
    "GameSessionBase",
    "MatchRecord",
    "MatchRecords",
    "MatchResult",
    "MatchStatus",
    "OfficialMatchResult",
    "OfficialMatchStatus",
    "SolverBase",
    "SolverSummary",
    "TurnTransition",
    "iter_matches",
    "read_solver_name",
    "run_arena",
    "run_match",
    "run_official_match",
]
