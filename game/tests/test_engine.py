"""手作り盤面で公式エンジンのルールを検査する。"""

from __future__ import annotations

from typing import cast

import pytest

from game_solver.game import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    Action,
    BatteryFacility,
    EmergencyFacility,
    Facility,
    Game,
    GameEngine,
    PowerPlant,
    Problem,
    Rotate,
    Wait,
    Wire,
)

HOSPITAL = Rotate(1, 1, LEFT | UP)
COMMUNICATIONS = Rotate(1, 1, LEFT | DOWN)


def _switchboard(turn_limit: int) -> Problem:
    """左の発電所から一枚の曲がり角で南北の送電先を切り替える。"""

    return Problem(
        (
            (None, BatteryFacility(4, 2)),
            (PowerPlant(), Wire(UP | RIGHT)),
            (None, EmergencyFacility(3, deadline=2, bonus=6)),
        ),
        turn_limit,
    )


@pytest.mark.parametrize(
    ("actions", "turn_points", "total"),
    [
        ((HOSPITAL, Wait(), Wait()), (4, 4, 4), 12),
        ((COMMUNICATIONS, HOSPITAL, COMMUNICATIONS), (9, 4, 7), 20),
        ((HOSPITAL, COMMUNICATIONS, Wait()), (4, 13, 7), 24),
    ],
)
def test_design_scoring_examples(
    actions: tuple[Action, ...], turn_points: tuple[int, ...], total: int
) -> None:
    """設計書の送電順ごとに各ターンの得点と公式採点結果が一致する。"""

    problem = _switchboard(3)
    engine = GameEngine(problem)

    state = engine.initial_state()
    for action, points in zip(actions, turn_points, strict=True):
        updated = engine.apply_action(state, action)
        assert updated.total_score - state.total_score == points
        state = updated

    assert engine.is_terminal(state)
    assert engine.legal_actions(state) == ()
    assert not engine.is_legal_action(state, Wait())
    with pytest.raises(ValueError):
        engine.apply_action(state, Wait())
    assert Game().score(problem, actions) == total


def test_battery_depletes_and_recharges() -> None:
    """停電中に二回だけ加点し、再通電すると満充電に戻る。"""

    engine = GameEngine(_switchboard(6))

    state = engine.initial_state()
    assert state.battery_charge == bytes([0])
    for action, charge, points in (
        (HOSPITAL, 2, 4),
        (COMMUNICATIONS, 1, 13),
        (Wait(), 0, 7),
        (Wait(), 0, 3),
        (HOSPITAL, 2, 4),
    ):
        updated = engine.apply_action(state, action)
        assert updated.battery_charge == bytes([charge])
        assert updated.total_score - state.total_score == points
        state = updated


def test_late_initial_restoration() -> None:
    """期限後の初回通電は基本点のみで、初回通電記録は残る。"""

    engine = GameEngine(_switchboard(4))

    initial = engine.initial_state()
    waiting = engine.apply_action(engine.apply_action(initial, Wait()), Wait())
    late = engine.apply_action(waiting, COMMUNICATIONS)

    assert late.emergency_ever_powered == bytes([1])
    assert late.total_score == 3
    assert (
        waiting.emergency_ever_powered == initial.emergency_ever_powered == bytes([0])
    )
    assert engine.apply_action(initial, COMMUNICATIONS).total_score == 9


def test_initial_power_does_not_process_facilities() -> None:
    """初期配線が通電済みでも最初の着手まで蓄電と採点を行わない。"""

    engine = GameEngine(
        Problem(((PowerPlant(), Wire(LEFT | RIGHT), BatteryFacility(4, 2)),), 2)
    )

    initial = engine.initial_state()
    assert engine.powered_cells(initial) == {(0, 0), (1, 0), (2, 0)}
    assert initial.battery_charge == bytes([0])
    assert initial.turn == initial.total_score == 0

    waiting = engine.apply_action(initial, Wait())
    assert waiting.wire_masks is initial.wire_masks
    assert waiting.battery_charge == bytes([2])
    assert waiting.total_score == 4
    assert engine.apply_action(initial, Rotate(1, 0, UP | DOWN)).total_score == 0


def test_connectivity() -> None:
    """逆向きの接続口を要し、施設経由や発電所からの直接給電はできない。"""

    engine = GameEngine(
        Problem(
            (
                (PowerPlant(), Wire(LEFT | RIGHT), Wire(UP | DOWN), Facility(2)),
                (Facility(3), None, None, None),
            ),
            2,
        )
    )

    initial = engine.initial_state()
    assert engine.powered_cells(initial) == {(0, 0), (1, 0)}
    connected = engine.apply_action(initial, Rotate(2, 0, LEFT | RIGHT))
    assert engine.powered_cells(connected) == {(0, 0), (1, 0), (2, 0), (3, 0)}
    assert connected.total_score == 2

    blocked = GameEngine(
        Problem(
            (
                (
                    PowerPlant(),
                    Wire(LEFT | RIGHT),
                    Facility(2),
                    Wire(LEFT | RIGHT),
                    Facility(3),
                ),
            ),
            1,
        )
    )
    assert blocked.powered_cells(blocked.initial_state()) == {(0, 0), (1, 0), (2, 0)}


def test_rotation_legality() -> None:
    """列挙と判定は一致し、形状変更、同じ向き、範囲外の手を拒否する。"""

    engine = GameEngine(_switchboard(2))

    state = engine.initial_state()
    expected = {Wait(), HOSPITAL, COMMUNICATIONS, Rotate(1, 1, RIGHT | DOWN)}
    assert set(engine.legal_actions(state)) == expected
    for x in range(-1, 3):
        for y in range(-1, 4):
            for mask in range(-1, 17):
                action = Rotate(x, y, mask)
                assert engine.is_legal_action(state, action) == (action in expected)
    with pytest.raises(ValueError):
        engine.apply_action(state, Rotate(1, 1, LEFT | RIGHT))


def test_problem_rejects_invalid_board() -> None:
    """盤面の形、発電所数、配線形状、蓄電容量を検証する。"""

    with pytest.raises(ValueError):
        Problem(((PowerPlant(),), (None, None)), 2)
    with pytest.raises(ValueError):
        Problem(((Facility(1),),), 2)
    with pytest.raises(ValueError):
        Problem(((PowerPlant(), Wire(UP)),), 2)
    with pytest.raises(ValueError):
        Problem(((PowerPlant(), BatteryFacility(4, 256)),), 2)


def test_non_integer_wire_masks_are_rejected_at_boundaries() -> None:
    """整数と等値の浮動小数点マスクを盤面と着手の入口で拒否する。"""

    # 呼び出し側が型チェックを通さずに値を渡す場合を再現する。
    mask = cast(int, float(LEFT | UP))
    with pytest.raises(ValueError, match="unsupported wire mask"):
        Problem(((PowerPlant(), Wire(mask), Facility(1)),), 2)

    engine = GameEngine(_switchboard(2))
    state = engine.initial_state()
    action = Rotate(HOSPITAL.x, HOSPITAL.y, mask)
    assert not engine.is_legal_action(state, action)
    with pytest.raises(ValueError):
        engine.apply_action(state, action)


def test_multiple_power_plants() -> None:
    """各発電所から給電し、両方から受電する施設にも一度だけ加点する。"""

    problem = Problem(
        (
            (
                PowerPlant(),
                Wire(LEFT | RIGHT),
                Facility(3),
                Wire(LEFT | RIGHT),
                PowerPlant(),
                Wire(LEFT | RIGHT),
                Facility(5),
            ),
            (None, None, None, None, Facility(7), None, None),
        ),
        turn_limit=2,
    )
    engine = GameEngine(problem)

    initial = engine.initial_state()
    assert engine.powered_cells(initial) == {(x, 0) for x in range(7)}
    assert engine.apply_action(initial, Wait()).total_score == 8

    switched = engine.apply_action(initial, Rotate(5, 0, UP | DOWN))
    assert engine.powered_cells(switched) == {(x, 0) for x in range(5)}
    assert switched.total_score == 3

    isolated = engine.apply_action(switched, Rotate(3, 0, UP | DOWN))
    assert engine.powered_cells(isolated) == {(0, 0), (1, 0), (2, 0), (4, 0)}
    assert isolated.total_score == 6
