"""参加者が継承するソルバーを公開する。"""

from __future__ import annotations

from game_solver.core import SolverBase

from .action import Action
from .problem import Problem


class Solver(SolverBase[Problem, Action]):
    """参加者向けの抽象クラス。solve に操作列を決める戦略を実装する。"""
