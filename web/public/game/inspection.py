"""ブラウザーで実行中のゲームを読み取り専用で調べる。"""

import json

import arcade

from game_solver.core.codec import JsonValue
from game_solver.game import (
    Action,
    BatteryFacility,
    Cell,
    EmergencyFacility,
    Facility,
    GameEngine,
    PowerPlant,
    Problem,
    Rotate,
    State,
    Wait,
    Wire,
)
from game_solver.gui.presentation.history_view import HistoryView
from game_solver.gui.presentation.play_views import ManualGameView
from game_solver.gui.presentation.title_view import TitleView


def _encode_cell(cell: Cell) -> JsonValue:
    """初期盤面のマスを種類と設定値に変換する。"""

    match cell:
        case PowerPlant():
            return {"type": "powerPlant"}
        case Wire(initial_mask=mask):
            return {"type": "wire", "initialMask": mask}
        case Facility(points=points):
            return {"type": "facility", "points": points}
        case BatteryFacility(points=points, capacity=capacity):
            return {"type": "battery", "points": points, "capacity": capacity}
        case EmergencyFacility(points=points, deadline=deadline, bonus=bonus):
            return {
                "type": "emergency",
                "points": points,
                "deadline": deadline,
                "bonus": bonus,
            }
        case None:
            return None


def _encode_problem(problem: Problem) -> JsonValue:
    """固定の問題情報を JSON で扱える値に変換する。"""

    return {
        "width": problem.width,
        "height": problem.height,
        "turnLimit": problem.turn_limit,
        "board": [[_encode_cell(cell) for cell in row] for row in problem.board],
        "batteryPositions": [list(pos) for pos in problem.battery_positions],
        "emergencyPositions": [list(pos) for pos in problem.emergency_positions],
    }


def _encode_action(action: Action) -> JsonValue:
    """操作を種類と回転先の情報を持つ JSON オブジェクトに変換する。"""

    match action:
        case Rotate(x=x, y=y, orientation=orientation):
            return {"type": "rotate", "x": x, "y": y, "orientation": orientation}
        case Wait():
            return {"type": "wait"}


def _encode_state(state: State, powered_cells: frozenset[tuple[int, int]]) -> JsonValue:
    """確定状態と通電している座標を JSON で扱える値に変換する。"""

    return {
        "turn": state.turn,
        "score": state.total_score,
        "wireMasks": list(state.wire_masks),
        "batteryCharge": list(state.battery_charge),
        "emergencyEverPowered": list(state.emergency_ever_powered),
        "poweredCells": [list(pos) for pos in sorted(powered_cells)],
    }


class GameInspection:
    """現在表示中の画面から状態を取得する撮影用 API。"""

    def get_status(self) -> str:
        """画面、進行状態、手動操作の選択状況を返す。"""

        view = arcade.get_window().current_view

        if isinstance(view, TitleView):
            return json.dumps(
                {"screen": "title", "seed": view.seed, "error": view.error}
            )

        if isinstance(view, ManualGameView):
            play = view.play
            progress = play.progress
            cursor = play.cursor_position
            preview_position = play.preview_position
            preview = play.preview
            preview_action = None
            if preview is not None and preview_position is not None:
                x, y = preview_position
                mask = progress.analysis.wire_mask(preview, x, y)
                preview_action = _encode_action(Rotate(x, y, mask))

            return json.dumps(
                {
                    "screen": "result" if progress.finished else "playing",
                    "seed": str(view.seed),
                    "turn": progress.state.turn,
                    "turnLimit": progress.problem.turn_limit,
                    "score": progress.state.total_score,
                    "displayScore": progress.display_score,
                    "acceptsInput": play.accepts_input,
                    "animating": progress.effects is not None,
                    "cursor": cursor,
                    "previewAction": preview_action,
                    "rotationChoices": [
                        _encode_action(action)
                        for action in progress.analysis.rotation_actions(
                            progress.state, *cursor
                        )
                    ]
                    if cursor is not None
                    else [],
                    "canConfirm": play.can_confirm,
                }
            )

        if isinstance(view, HistoryView):
            return json.dumps(
                {
                    "screen": "history",
                    "seed": str(view.seed),
                    "turn": view.review.turn,
                    "turnLimit": view.review.last_turn,
                    "score": view.review.state.total_score,
                    "acceptsInput": False,
                }
            )

        return json.dumps({"screen": "unknown"})

    def get_problem(self) -> str:
        """現在のプレイまたは履歴閲覧の固定情報を返す。"""

        view = arcade.get_window().current_view

        if isinstance(view, ManualGameView):
            return json.dumps(_encode_problem(view.play.progress.problem))

        if isinstance(view, HistoryView):
            return json.dumps(_encode_problem(view.review.problem))

        return json.dumps(None)

    def get_state(self) -> str:
        """現在の確定状態を返す。履歴画面では閲覧中の状態を返す。"""

        view = arcade.get_window().current_view

        if isinstance(view, ManualGameView):
            session = view.play.progress.session
            return json.dumps(_encode_state(session.state, session.powered_cells()))

        if isinstance(view, HistoryView):
            state = view.review.state
            engine = GameEngine(view.review.problem)
            return json.dumps(_encode_state(state, engine.powered_cells(state)))

        return json.dumps(None)

    def get_legal_actions(self) -> str:
        """手動プレイの確定状態における合法手を返す。"""

        view = arcade.get_window().current_view

        if isinstance(view, ManualGameView):
            return json.dumps(
                [
                    _encode_action(action)
                    for action in view.play.progress.session.legal_actions()
                ]
            )

        return json.dumps([])

    def get_history(self) -> str:
        """現在のプレイにおける確定済みの操作列を返す。"""

        view = arcade.get_window().current_view

        if isinstance(view, ManualGameView):
            actions = (action for action, _ in view.play.progress.session.history)
        elif isinstance(view, HistoryView):
            actions = iter(view.review.actions)
        else:
            return json.dumps([])

        return json.dumps([_encode_action(action) for action in actions])


game_inspection = GameInspection()
