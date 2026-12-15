"""人間プレイとソルバ再生で使う盤面設定。"""

from dataclasses import dataclass

from game_solver.game import Problem
from game_solver.game.constants import BOARD_HEIGHT, BOARD_WIDTH, TURN_LIMIT
from game_solver.game.generation import generate_competition_problem


@dataclass(frozen=True)
class BoardSettings:
    seed: int
    width: int = BOARD_WIDTH
    height: int = BOARD_HEIGHT
    turns: int = TURN_LIMIT

    def create_problem(self) -> Problem:
        if not 5 <= self.width <= 20 or not 5 <= self.height <= 20:
            raise ValueError("Practice board size: 5x5 to 20x20")
        if not self.width <= self.turns <= 999:
            raise ValueError("Practice turns: at least the board width, at most 999")

        return generate_competition_problem(
            self.seed, self.width, self.height, self.turns
        )
