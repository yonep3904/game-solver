"""手動プレイのセッションに端末向けの盤面表示を追加する。"""

from __future__ import annotations

import re
from itertools import zip_longest
from typing import TYPE_CHECKING

from ._board_text import render_board, render_problem
from .problem import (
    BatteryFacility,
    EmergencyFacility,
    PowerPlant,
)
from .session import GameSession

if TYPE_CHECKING:
    from .engine import GameEngine
    from .problem import Cell
    from .state import State

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _color_tile(cell: Cell, lines: tuple[str, ...], powered: bool) -> tuple[str, ...]:
    """端末用の ANSI 色をタイルに付ける。"""

    style = (
        "1;33"
        if powered
        else {
            PowerPlant: "1;36",
            BatteryFacility: "1;32",
            EmergencyFacility: "1;35",
        }.get(type(cell))
    )

    if style:
        return tuple(f"\x1b[{style}m{line}\x1b[0m" for line in lines)

    return lines


def _render_state(engine: GameEngine, state: State, *, color: bool) -> str:
    """現在の配線、受電先、蓄電残量、復旧記録、得点を表示する。"""

    problem = engine.problem
    powered = engine.powered_cells(state)
    lines = [
        "State (current board)",
        *render_board(
            problem, state.wire_masks, powered, style=_color_tile if color else None
        ),
        f"Turn: {state.turn}/{problem.turn_limit}  Total score: {state.total_score}",
        "* powered wire  o unpowered wire  + powered facility",
    ]

    for (x, y), charge in zip(
        problem.battery_positions, state.battery_charge, strict=True
    ):
        lines.append(f"B ({x},{y})  charge={charge}")

    for (x, y), restored in zip(
        problem.emergency_positions, state.emergency_ever_powered, strict=True
    ):
        cell = problem.board[y][x]
        assert isinstance(cell, EmergencyFacility)
        remaining = max(0, cell.deadline - state.turn)
        history = "yes" if restored else "no"
        lines.append(
            f"E ({x},{y})  ever powered={history}  turns to deadline={remaining}"
        )

    return "\n".join(lines)


def _side_by_side(left: str, right: str) -> str:
    """ANSI 色指定を幅に含めず、二つの表示を同じ行に並べる。"""

    left_lines = left.splitlines()
    right_lines = right.splitlines()
    width = max(len(_ANSI.sub("", line)) for line in left_lines)

    return "\n".join(
        left_line + " " * (width - len(_ANSI.sub("", left_line))) + " | " + right_line
        for left_line, right_line in zip_longest(left_lines, right_lines, fillvalue="")
    )


class CuiGameSession(GameSession):
    """公式ルールで進行し、初期盤面と現在盤面を端末向けに表示する。"""

    def visualize(self, *, color: bool = True) -> str:
        """問題の初期盤面と現在盤面を横に並べた文字列を返す。"""

        return _side_by_side(
            render_problem(self.problem, style=_color_tile if color else None),
            _render_state(self._engine, self.state, color=color),
        )
