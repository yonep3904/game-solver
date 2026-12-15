"""盤面と施設情報を等幅のテキストに整形する。"""

from __future__ import annotations

from collections.abc import Callable

from .problem import (
    BatteryFacility,
    Cell,
    EmergencyFacility,
    Facility,
    PowerPlant,
    Problem,
    Wire,
)
from .wire import DOWN, LEFT, RIGHT, UP, WireMask

_TILE_WIDTH = 7
_ARM_WIDTH = _TILE_WIDTH // 2

type TileStyle = Callable[[Cell, tuple[str, ...], bool], tuple[str, ...]]


def _tile(cell: Cell, mask: WireMask, *, powered: bool) -> tuple[str, ...]:
    """1マスを3行で描き、配線の接続口と受電状態を示す。"""

    blank = " " * _TILE_WIDTH
    match cell:
        case Wire():
            up = "|" if mask & UP else " "
            down = "|" if mask & DOWN else " "
            left = ("-" if mask & LEFT else " ") * _ARM_WIDTH
            right = ("-" if mask & RIGHT else " ") * _ARM_WIDTH
            lines = (
                up.center(_TILE_WIDTH),
                f"{left}{'*' if powered else 'o'}{right}",
                down.center(_TILE_WIDTH),
            )

        case PowerPlant():
            lines = (blank, "P".center(_TILE_WIDTH), blank)

        case _:
            symbol = {Facility: "F", BatteryFacility: "B", EmergencyFacility: "E"}.get(
                type(cell), " "
            )
            label = f"{symbol}+" if powered else symbol
            lines = (blank, label.center(_TILE_WIDTH), blank)

    return lines


def render_board(
    problem: Problem,
    masks: bytes,
    powered: frozenset[tuple[int, int]],
    *,
    style: TileStyle | None = None,
) -> list[str]:
    """各マスを座標付きの格子に配置する。"""

    lines = [
        "    " + " ".join(str(x).center(_TILE_WIDTH) for x in range(problem.width))
    ]
    border = "   +" + "+".join(["-" * _TILE_WIDTH] * problem.width) + "+"
    lines.append(border)

    for y, row in enumerate(problem.board):
        tiles: list[tuple[str, ...]] = []

        for x, cell in enumerate(row):
            is_powered = (x, y) in powered
            tile = _tile(cell, masks[y * problem.width + x], powered=is_powered)
            tiles.append(style(cell, tile, is_powered) if style is not None else tile)

        for line_no, parts in enumerate(zip(*tiles, strict=True)):
            prefix = f"{y:>3}" if line_no == 1 else "   "
            lines.append(prefix + "|" + "|".join(parts) + "|")

        lines.append(border)

    return lines


def render_problem(problem: Problem, *, style: TileStyle | None = None) -> str:
    """初期配線と施設の固定設定を表示する。"""

    masks = bytes(
        cell.initial_mask if isinstance(cell, Wire) else 0
        for row in problem.board
        for cell in row
    )

    lines = [
        "Problem (initial board)",
        *render_board(problem, masks, frozenset(), style=style),
    ]
    lines.append(f"Turn limit: {problem.turn_limit}")
    lines.append("P plant  F facility  B battery  E emergency  . empty")

    for y, row in enumerate(problem.board):
        for x, cell in enumerate(row):
            match cell:
                case Facility(points):
                    lines.append(f"F ({x},{y})  points={points}")
                case BatteryFacility(points, capacity):
                    lines.append(f"B ({x},{y})  points={points}  capacity={capacity}")
                case EmergencyFacility(points, deadline, bonus):
                    lines.append(
                        f"E ({x},{y})  points={points}  deadline={deadline}  bonus={bonus}"
                    )

    return "\n".join(lines)
