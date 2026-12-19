"""競技基盤向けに問題生成と公式採点を提供する。"""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from typing import Final

from game_solver.core import GameBase

from .action import Action
from .constants import BOARD_HEIGHT, BOARD_WIDTH, TURN_LIMIT
from .engine import GameEngine
from .generation import generate_competition_problem
from .problem import Problem

_LRU_CACHE_SIZE: Final = 8


class Game(GameBase[Problem, Action]):
    """公式エンジンで提出された操作列を採点する。"""

    def __init__(self) -> None:
        self._cached_create_problem = lru_cache(maxsize=_LRU_CACHE_SIZE)(
            self._create_problem
        )

    def create_problem(self, seed: int) -> Problem:
        """指定された seed で競技用の問題を生成する。"""

        return self._cached_create_problem(seed)

    def score(self, problem: Problem, actions: Sequence[Action]) -> int:
        """合法な操作列を終了まで再生し、公式の最終得点を返す。

        Raises:
            ValueError: 操作が不正、または操作列の長さが不適切な場合。
        """
        engine = GameEngine(problem)
        state = engine.initial_state()

        for action in actions:
            if engine.is_terminal(state):
                raise ValueError("Action sequence continues after the game ends")
            state = engine.apply_action(state, action)

        if not engine.is_terminal(state):
            raise ValueError("Action sequence ends before the game is finished")

        return engine.score(state)

    @staticmethod
    def _create_problem(seed: int) -> Problem:
        """指定された seed で競技用の問題を生成する。"""

        return generate_competition_problem(seed, BOARD_WIDTH, BOARD_HEIGHT, TURN_LIMIT)
