"""ネイティブ GUI と公式の状態遷移・採点の対応を検証する。"""

import pytest

from game_solver.core import MatchResult
from game_solver.game import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    BatteryFacility,
    EmergencyFacility,
    Facility,
    Game,
    GameEngine,
    GameSession,
    PowerPlant,
    Problem,
    Rotate,
    Wait,
    Wire,
)
from game_solver.gui.logic import (
    BoardAnalysis,
    BoardViewFactory,
    FacilityAward,
    HistoryReview,
    ManualPlay,
    PowerChange,
    SolverReplay,
    TurnEffects,
)
from game_solver.gui.logic.turn_effects import POINT_LIFETIME
from game_solver.gui.presentation.effects import SCORE_GAIN_SLOT_COUNT, score_gains
from game_solver.gui.presentation.interface import (
    EMERGENCY_COLOR,
    POWERED_COLOR,
    STORED_COLOR,
)
from game_solver.gui.presentation.lighting import Lighting
from game_solver.gui.presentation.title_view import (
    _CIRCUIT_EDGES_PER_SECOND,
    _CIRCUIT_FADE_IN_SECONDS,
    _CIRCUIT_FADE_OUT_SECONDS,
    _CIRCUIT_PATH,
    _CIRCUIT_PAUSE_SECONDS,
    _circuit_light,
)


def test_title_circuit_light_grows_shrinks_and_pauses_before_restart() -> None:
    """光が始点で拡大し、終点で収縮し、消灯時間を挟んで再開することを確認する。"""

    travel = (len(_CIRCUIT_PATH) - 1) / _CIRCUIT_EDGES_PER_SECOND
    arrival = _CIRCUIT_FADE_IN_SECONDS + travel
    cycle = arrival + _CIRCUIT_FADE_OUT_SECONDS + _CIRCUIT_PAUSE_SECONDS
    assert _CIRCUIT_FADE_IN_SECONDS < _CIRCUIT_FADE_OUT_SECONDS

    assert _circuit_light(0) == (_CIRCUIT_PATH[0], 0.0)
    assert _circuit_light(_CIRCUIT_FADE_IN_SECONDS / 2) == (_CIRCUIT_PATH[0], 0.5)
    assert _circuit_light(_CIRCUIT_FADE_IN_SECONDS) == (_CIRCUIT_PATH[0], 1.0)
    assert _circuit_light(arrival) == (_CIRCUIT_PATH[-1], 1.0)

    light = _circuit_light(arrival + _CIRCUIT_FADE_OUT_SECONDS / 2)
    assert light is not None
    position, scale = light
    assert position == _CIRCUIT_PATH[-1]
    assert scale == pytest.approx(0.5)

    assert (
        _circuit_light(arrival + _CIRCUIT_FADE_OUT_SECONDS + _CIRCUIT_PAUSE_SECONDS / 2)
        is None
    )
    assert _circuit_light(cycle) == (_CIRCUIT_PATH[0], 0.0)
    assert _circuit_light(cycle * 2) == (_CIRCUIT_PATH[0], 0.0)


def _click(play: ManualPlay, x: int, y: int) -> None:
    """マウス操作と同様に、操作対象を設定して回転候補を切り替える。"""

    play.set_cursor((x, y))
    play.cycle_rotation()


def test_history_review_restores_states_scores_and_facility_status() -> None:
    """初期から最終まで閲覧し、前後移動で確定状態を復元できることを確認する。"""

    problem = Problem(
        (
            (PowerPlant(), Wire(LEFT | RIGHT), BatteryFacility(4, 2)),
            (None, None, None),
            (PowerPlant(), Wire(UP | DOWN), EmergencyFacility(3, 3, 6)),
        ),
        turn_limit=4,
    )
    engine = GameEngine(problem)
    session = GameSession(problem, engine=engine)
    session.step(Wait())
    session.step(Rotate(1, 0, UP | DOWN))
    session.step(Rotate(1, 2, LEFT | RIGHT))
    history = session.history
    review = HistoryReview(session, BoardViewFactory(BoardAnalysis(engine)))

    assert review.turn == 0 and review.last_turn == 3
    assert not review.can_go_back and review.can_go_forward
    assert review.state == session.initial_state
    assert review.action is None and review.gain == 0
    assert review.board_view.action_position is None
    assert review.board_view.battery_at(2, 0).after == 0
    assert review.board_view.emergency_at(2, 2, 3).after == 3

    review.move(1)
    assert review.action == Wait()
    assert review.gain == 4
    assert review.board_view.battery_at(2, 0).after == 2
    assert review.board_view.action_position is None

    review.move(1)
    assert review.action == Rotate(1, 0, UP | DOWN)
    assert review.board_view.action_position == (1, 0)
    assert review.board_view.wire_at(1, 0).mask == UP | DOWN
    assert review.board_view.wire_at(1, 0).clockwise_degrees == 0
    assert review.board_view.battery_at(2, 0).after == 1
    assert review.board_view.emergency_at(2, 2, 3).after == 1
    lighting = Lighting()
    lighting.update(review.board_view, None)
    assert lighting.tile(2, 0).color == STORED_COLOR

    review.seek(99)
    assert review.turn == 3 and not review.can_go_forward
    assert review.gain == 13 and review.state.total_score == 21
    assert review.board_view.battery_at(2, 0).after == 0
    assert review.board_view.emergency_at(2, 2, 3).after == 0
    assert review.board_view.action_position == (1, 2)
    assert review.board_view.power_diff[2][2] == PowerChange.KEPT
    assert not review.board_view.is_preview
    assert review.board_view.preview_position is None
    assert review.board_view.cursor_position is None

    # 過去へ戻っても履歴や表示する状態は変化しない
    review.move(-1)
    assert review.state == history[1][1]
    assert review.board_view.battery_at(2, 0).after == 1
    review.seek(-99)
    assert review.turn == 0 and review.state == session.initial_state
    assert session.history == history and session.state == history[-1][1]

    # 閲覧中の履歴は取得時点のものなので、元のセッションの進行から独立している
    session.step(Wait())
    assert review.last_turn == 3
    review.seek(review.last_turn)
    assert review.state == history[-1][1]


def test_history_review_with_no_actions() -> None:
    """初期状態だけの履歴は、どちらの方向にも移動できないことを確認する。"""

    problem = Problem(((PowerPlant(), Wire(LEFT | RIGHT), Facility(2)),), turn_limit=1)
    engine = GameEngine(problem)
    session = GameSession(problem, engine=engine)
    review = HistoryReview(session, BoardViewFactory(BoardAnalysis(engine)))
    review.move(-1)
    review.move(1)
    assert review.turn == review.last_turn == 0
    assert not review.can_go_back and not review.can_go_forward
    assert review.state == session.initial_state and review.gain == 0


def test_cursor_and_preview_are_independent() -> None:
    """操作対象の移動や解除によって回転候補と確定履歴が変化しない。"""

    problem = Problem(
        ((PowerPlant(), Wire(LEFT | RIGHT), Wire(LEFT | RIGHT), Facility(2)),),
        turn_limit=2,
    )
    play = ManualPlay(problem)
    initial = play.progress.state
    _click(play, 1, 0)
    preview = play.preview
    score = play.score_preview

    play.set_cursor((2, 0))
    board = play.board_view
    assert board.cursor_position == (2, 0)
    assert board.preview_position == (1, 0)
    assert play.preview == preview and play.score_preview == score

    play.set_cursor((3, 0))
    assert play.board_view.cursor_position is None
    play.cycle_rotation()
    assert play.preview == preview
    assert play.progress.state == initial and not play.progress.session.history

    play.set_cursor((2, 0))
    play.cycle_rotation()
    assert play.board_view.preview_position == (2, 0)
    play.reset()
    assert play.board_view.cursor_position == (2, 0)
    assert play.board_view.preview_position is None
    play.restart()
    assert play.board_view.cursor_position is None


def test_cursor_movement_skips_unrotatable_cells_and_uses_directional_fallback() -> (
    None
):
    """空白・施設・十字型を飛び越え、直線上に候補がない方向でも移動する。"""

    problem = Problem(
        (
            (
                PowerPlant(),
                Wire(LEFT | RIGHT),
                None,
                Wire(UP | RIGHT | DOWN | LEFT),
                Facility(2),
                Wire(LEFT | RIGHT),
            ),
            (None, None, None, Wire(UP | DOWN), None, None),
            (Wire(UP | DOWN), None, None, None, None, None),
        ),
        turn_limit=2,
    )
    play = ManualPlay(problem)
    initial = play.progress.state

    play.move_cursor(1, 0)
    assert play.cursor_position == (1, 0)
    play.move_cursor(1, 0)
    assert play.cursor_position == (5, 0)
    play.move_cursor(1, 0)
    assert play.cursor_position == (5, 0)
    play.move_cursor(-1, 0)
    assert play.cursor_position == (1, 0)
    play.move_cursor(0, 1)
    assert play.cursor_position == (0, 2)
    play.move_cursor(0, -1)
    assert play.cursor_position == (1, 0)
    assert play.preview is None and play.progress.state == initial
    assert not play.progress.session.history


def test_cursor_restores_preview_or_last_rotation_after_waiting() -> None:
    """操作対象を失ってもプレビューや直近の回転手に戻り、待機では位置を失わない。"""

    problem = Problem(
        ((PowerPlant(), Wire(LEFT | RIGHT), Wire(LEFT | RIGHT), Facility(2)),),
        turn_limit=4,
    )
    play = ManualPlay(problem)
    _click(play, 2, 0)
    play.set_cursor(None)
    play.move_cursor(-1, 0)
    assert play.cursor_position == (2, 0)
    play.confirm()

    play.move_cursor(-1, 0)
    assert play.board_view.cursor_position is None
    assert play.cursor_position == (2, 0)
    play.update(2)
    play.wait()
    play.update(2)
    play.set_cursor(None)
    play.move_cursor(-1, 0)
    assert play.cursor_position == (2, 0)
    assert len(play.progress.session.history) == 2

    play.move_cursor(-1, 0)
    assert play.cursor_position == (1, 0)
    play.restart()
    play.move_cursor(-1, 0)
    assert play.cursor_position == (1, 0)


def test_cursor_stays_empty_on_board_without_rotatable_wires() -> None:
    """回転可能なマスがない場合は、十字キーを押しても何も選択しない。"""

    problem = Problem(
        ((PowerPlant(), Wire(UP | RIGHT | DOWN | LEFT), Facility(2)),), turn_limit=2
    )
    play = ManualPlay(problem)
    play.move_cursor(1, 0)
    assert play.cursor_position is None
    play.cycle_rotation()
    assert play.preview is None


def test_preview_switch_reset_and_wait_leave_rotation_uncommitted() -> None:
    """回転候補の切り替え、取消、待機が確定状態に正しく反映されることを確認する。"""

    problem = Problem(
        (
            (PowerPlant(), Wire(LEFT | RIGHT), Wire(LEFT | DOWN)),
            (None, Wire(UP | RIGHT | DOWN | LEFT), Facility(2)),
        ),
        turn_limit=2,
    )
    play = ManualPlay(problem)
    initial = play.progress.state
    assert play.can_rotate_at(1, 0)
    assert not play.can_rotate_at(1, 1)
    assert play.score_preview.wait_gain == 2
    assert play.score_preview.rotation_gain is None
    with pytest.raises(ValueError, match="No rotation"):
        play.confirm()
    _click(play, 1, 1)
    assert play.preview_position is None
    _click(play, 1, 0)
    assert play.preview_position == (1, 0)
    assert play.can_confirm
    assert play.preview is not None and play.preview.wire_masks[1] == UP | DOWN
    preview = play.board_view
    assert preview.is_preview and preview.preview_position == (1, 0)
    assert preview.power_diff[1][2] == PowerChange.LOST
    assert preview.wire_mask_at(1, 0) == UP | DOWN
    assert preview.wire_at(1, 0).mask == LEFT | RIGHT
    assert preview.wire_at(1, 0).clockwise_degrees == 0
    assert play.update(0.1) == ()
    assert 0 < play.board_view.wire_at(1, 0).clockwise_degrees < 90
    assert play.score_preview.rotation_gain == 0
    assert play.score_preview.gain_over_wait == -2
    _click(play, 1, 0)
    assert play.preview_position is None
    for mask in (LEFT | UP, UP | RIGHT, RIGHT | DOWN):
        _click(play, 2, 0)
        assert play.preview_position == (2, 0)
        assert play.preview is not None and play.preview.wire_masks[2] == mask
    _click(play, 1, 0)
    assert play.preview_position == (1, 0)
    assert play.can_confirm
    assert play.preview is not None and play.preview.wire_masks[1] == UP | DOWN
    play.reset()
    assert play.preview is None
    _click(play, 1, 0)
    assert play.progress.state == initial
    assert play.progress.session.history == ()
    play.wait()
    play.wait()
    assert play.progress.state.wire_masks == initial.wire_masks
    assert play.progress.session.history == ((Wait(), play.progress.state),)
    effects = play.progress.effects
    assert effects is not None
    assert not play.board_view.is_preview
    (event,) = play.update(2)
    assert event.award.total == 2
    assert play.progress.effects is None
    assert play.update(0) == ()
    assert play.progress.display_score == 2


def test_awards_include_deadline_bonus_and_last_battery_charge() -> None:
    """締め切り当日のボーナスと最後の蓄電加点を確認する。"""

    problem = Problem(
        (
            (BatteryFacility(4, 1), EmergencyFacility(3, 1, 6)),
            (Wire(UP | RIGHT), Wire(LEFT | UP | RIGHT)),
            (None, PowerPlant()),
        ),
        turn_limit=3,
    )
    play = ManualPlay(problem)
    for _ in range(3):
        _click(play, 1, 1)
    play.confirm()
    effects = play.progress.effects
    assert effects is not None
    assert set(effects.arrivals) == {(1, 1), (0, 1), (0, 0), (1, 0)}
    events = play.update(2)
    assert {event.award.total for event in events} == {4, 9}
    assert sum(event.award.total for event in events) == play.progress.state.total_score
    for _ in range(3):
        _click(play, 1, 1)
    play.confirm()
    effects = play.progress.effects
    assert effects is not None
    play.update(2)
    for _ in range(2):
        _click(play, 1, 1)
    play.confirm()
    effects = play.progress.effects
    assert effects is not None
    event = effects.point_at(0, 0)
    assert event is not None
    assert event.award.battery and event.award.total == 4
    assert event.award.inflow_mask == 0
    assert play.progress.state.battery_charge == b"\x00"
    battery = play.board_view.battery_at(0, 0)
    assert (battery.before, battery.after) == (1, 0)
    assert play.update(2) == (event,)
    assert play.progress.display_score == Game().score(
        problem, tuple(action for action, _ in play.progress.session.history)
    )


@pytest.mark.parametrize("connect_on_deadline", [True, False])
def test_emergency_display_at_deadline(connect_on_deadline: bool) -> None:
    """締め切り時点の獲得可否と期限切れ後の表示を確認する。"""

    problem = Problem(
        ((PowerPlant(), Wire(UP | DOWN), EmergencyFacility(3, 2, 6)),),
        turn_limit=4,
    )
    play = ManualPlay(problem)
    initial = play.board_view.emergency_at(2, 0, 2)
    assert (initial.before, initial.after, initial.awarded) == (2, 2, False)
    play.wait()
    play.update(2)
    assert play.board_view.emergency_at(2, 0, 2).after == 1

    if connect_on_deadline:
        _click(play, 1, 0)
        preview = play.board_view.emergency_at(2, 0, 2)
        assert (preview.before, preview.after, preview.awarded) == (1, 0, True)
        play.confirm()
    else:
        play.wait()

    transition = play.board_view.emergency_at(2, 0, 2)
    assert (transition.before, transition.after, transition.awarded) == (
        1,
        0,
        connect_on_deadline,
    )
    play.update(2)
    expired = play.board_view.emergency_at(2, 0, 2)
    assert (expired.before, expired.after, expired.awarded) == (0, 0, False)
    if not connect_on_deadline:
        _click(play, 1, 0)
        assert not play.board_view.emergency_at(2, 0, 2).awarded
        play.confirm()
        play.update(2)
        assert play.progress.state.total_score == 3
    else:
        assert play.progress.state.total_score == 9


def test_emergency_display_preserves_bonus_until_award_animation_ends() -> None:
    """ボーナスの加点演出が終わるまで緊急表示が残ることを確認する。"""

    problem = Problem(
        ((PowerPlant(), Wire(UP | DOWN), EmergencyFacility(3, 3, 6)),),
        turn_limit=4,
    )
    play = ManualPlay(problem)
    lighting = Lighting()
    _click(play, 1, 0)
    preview = play.board_view.emergency_at(2, 0, 3)
    lighting.update(play.board_view, None)
    assert preview.awarded
    assert lighting.emergency_remaining(2, 0, preview) == 3
    play.confirm()
    effects = play.progress.effects
    assert effects is not None
    event = effects.point_at(2, 0)
    assert event is not None and event.award.bonus == 6

    def remaining() -> int:
        """現在の照明状態が返す緊急施設の残りターン数を取得する。"""

        board = play.board_view
        lighting.update(board, play.progress.effects)
        return lighting.emergency_remaining(2, 0, board.emergency_at(2, 0, 3))

    assert remaining() == 3
    play.update(event.at + POINT_LIFETIME / 2)
    assert remaining() == 3
    play.update(POINT_LIFETIME)
    assert remaining() == 0
    assert play.progress.state.turn == 1
    assert play.progress.state.total_score == 9


def test_power_flow_keeps_equal_arrivals_from_multiple_plants() -> None:
    """複数の発電所から同時に到達する伝搬経路を確認する。"""

    problem = Problem(
        ((PowerPlant(), Wire(UP | DOWN), PowerPlant()), (None, Facility(1), None)),
        turn_limit=1,
    )
    engine = GameEngine(problem)
    before = engine.initial_state()
    after = engine.apply_action(before, Rotate(1, 0, LEFT | RIGHT))

    distances, inflows = BoardAnalysis(engine).power_propagation(before, after)

    assert distances == ((0, 1, 0), (-1, -1, -1))
    assert inflows == ((0, LEFT | RIGHT, 0), (0, 0, 0))


def test_power_flow_tracks_both_sides_of_a_loop_without_backtracking() -> None:
    """ループの両側から伝搬し、逆流が生じないことを確認する。"""

    problem = Problem(
        (
            (PowerPlant(), None),
            (Wire(LEFT | RIGHT | DOWN), Wire(LEFT | DOWN)),
            (Wire(UP | RIGHT), Wire(UP | LEFT | DOWN)),
            (None, Facility(1)),
        ),
        turn_limit=1,
    )
    engine = GameEngine(problem)
    before = engine.initial_state()
    after = engine.apply_action(before, Rotate(0, 1, UP | RIGHT | DOWN))

    distances, inflows = BoardAnalysis(engine).power_propagation(before, after)

    assert distances == ((0, -1), (1, 2), (2, 3), (-1, 4))
    assert inflows == ((0, 0), (UP, LEFT), (UP, UP | LEFT), (0, UP))


def test_score_gains_follow_point_events_with_independent_slots() -> None:
    """同時刻・同色の加点は合算し、別時刻の加点は独立した位置で表示する。"""

    effects = TurnEffects(
        ((0, 0, 0, 1, 1),),
        ((0, 0, 0, 0, 0),),
        (
            (
                FacilityAward(3),
                FacilityAward(4, battery=True),
                FacilityAward(2),
                FacilityAward(5, bonus=7),
                FacilityAward(8),
            ),
        ),
        0,
        has_power_loss=False,
    )
    first = effects.point_at(0, 0)
    later = effects.point_at(3, 0)
    assert first is not None and later is not None
    assert score_gains(None) == score_gains(effects) == ()

    effects.advance(first.at)
    assert {gain.color: gain.points for gain in score_gains(effects)} == {
        POWERED_COLOR: 5,
        STORED_COLOR: 4,
    }
    first_slots = {gain.index: gain.slot for gain in score_gains(effects)}
    effects.advance(later.at - first.at)
    gains = score_gains(effects)
    assert {(gain.color, gain.points) for gain in gains} == {
        (POWERED_COLOR, 5),
        (STORED_COLOR, 4),
        (POWERED_COLOR, 8),
        (EMERGENCY_COLOR, 12),
    }
    slots = {gain.index: gain.slot for gain in gains}
    assert len(set(slots.values())) == len(slots)
    assert all(0 <= slot < SCORE_GAIN_SLOT_COUNT for slot in slots.values())
    assert all(slots[index] == slot for index, slot in first_slots.items())
    assert score_gains(effects, turn_number=0) == gains

    # ターンが変わると別の乱数列になる
    turn_slots = {
        tuple(gain.slot for gain in score_gains(effects, turn_number=turn))
        for turn in range(1, 6)
    }
    assert len(turn_slots) > 1

    effects.advance(POINT_LIFETIME - (later.at - first.at) + 0.01)
    active = score_gains(effects)
    assert {gain.color: gain.points for gain in active} == {
        POWERED_COLOR: 8,
        EMERGENCY_COLOR: 12,
    }
    assert all(gain.slot == slots[gain.index] for gain in active)
    assert all(0 < gain.alpha < 250 for gain in active)
    effects.advance(POINT_LIFETIME)
    assert score_gains(effects) == ()


def test_score_gains_allow_overlap_when_all_slots_are_occupied() -> None:
    """候補位置よりも表示数が多い場合は、加点を落とさず重なりを許容する。"""

    count = SCORE_GAIN_SLOT_COUNT + 2
    effects = TurnEffects(
        (tuple(range(1, count + 1)),),
        ((0,) * count,),
        (tuple(FacilityAward(points) for points in range(1, count + 1)),),
        0,
        has_power_loss=False,
    )
    last = effects.point_at(count - 1, 0)
    assert last is not None
    effects.advance(last.at)
    gains = score_gains(effects)

    assert [gain.points for gain in gains] == list(range(1, count + 1))
    assert len({gain.index for gain in gains}) == count
    assert (
        len({gain.slot for gain in gains[:SCORE_GAIN_SLOT_COUNT]})
        == SCORE_GAIN_SLOT_COUNT
    )
    assert all(0 <= gain.slot < SCORE_GAIN_SLOT_COUNT for gain in gains)
    assert score_gains(effects) == gains


def test_turn_effects_draw_two_pulses_for_one_facility_award() -> None:
    """一つの施設に二方向から伝搬する光と加点が対応することを確認する。"""

    problem = Problem(
        (
            (None, PowerPlant(), None),
            (Wire(RIGHT | DOWN), Wire(LEFT | RIGHT | DOWN), Wire(LEFT | DOWN)),
            (Wire(UP | RIGHT), Facility(5), Wire(UP | LEFT)),
        ),
        turn_limit=1,
    )
    play = ManualPlay(problem)
    # Use a T-junction with upward input and both horizontal outputs.
    for _ in range(2):
        _click(play, 1, 1)
    play.confirm()
    effects = play.progress.effects
    assert effects is not None
    before = play.progress.session.initial_state
    after = play.progress.state
    diff = play.progress.analysis.power_diff(before, after)
    assert play.board_view.power_diff == diff
    assert diff[0] == (PowerChange.OFF, PowerChange.KEPT, PowerChange.OFF)
    assert diff[2][1] == PowerChange.GAINED
    distances, inflows = play.progress.analysis.power_propagation(before, after)
    assert distances[0] == (-1, 0, -1)
    assert distances[2][1] == 4
    assert inflows[2][1] == LEFT | RIGHT
    incoming = [pulse for pulse in effects.pulses if pulse.edge[1] == (1, 2)]
    assert {pulse.edge[0] for pulse in incoming} == {(0, 2), (2, 2)}
    event = effects.point_at(1, 2)
    assert event is not None
    assert event.award.inflow_mask == LEFT | RIGHT
    assert all(pulse.end == event.at for pulse in incoming)
    assert event.newly_powered
    assert effects.shown_points == ()
    assert play.update(event.at) == (event,)
    assert play.progress.display_score == 5
    assert effects.shown_points == (event,)
    assert not play.update(0)
    assert play.progress.display_score == 5
    assert not effects.finished
    assert not play.update(2)
    assert effects.finished and play.progress.effects is None
    assert play.progress.display_score == 5


def test_replay_controller_owns_actions_timing_and_retry() -> None:
    """再生の待ち時間、演出終了後の余り時間、リトライを確認する。"""

    problem = Problem(((PowerPlant(), Wire(UP | DOWN), Facility(5)),), turn_limit=2)
    actions = (Rotate(1, 0, LEFT | RIGHT), Wait())
    result = MatchResult(problem, "ok", elapsed_sec=0.12, score=10, actions=actions)
    play = SolverReplay(result, "solver.py")

    assert play.solver_name == "solver.py"
    assert play.solver_elapsed_sec == 0.12
    assert play.board_view.preview_position is None
    assert play.progress.session.history == ()
    play.update(0.64)
    assert play.progress.state.turn == 0
    play.update(0.02)
    assert play.progress.state.turn == 1 and not play.board_view.is_preview
    assert play.progress.effects is not None
    play.update(0.01)
    assert play.progress.state.turn == 1

    play.update(play.progress.effects.remaining + 0.10)
    assert play.progress.effects is None
    assert play.progress.state.turn == 1
    play.update(0.06)
    assert play.progress.state.turn == 1
    play.update(0.02)
    assert play.progress.state.turn == 2

    play.update(2)
    assert play.progress.finished
    assert tuple(action for action, _ in play.progress.session.history) == actions
    manual = ManualPlay(problem)
    _click(manual, 1, 0)
    manual.confirm()
    manual.update(2)
    manual.wait()
    manual.update(2)
    assert manual.progress.finished
    assert play.progress.session.history == manual.progress.session.history
    solver_review = HistoryReview(play.progress.session, play.progress.board_views)
    manual_review = HistoryReview(manual.progress.session, manual.progress.board_views)
    for turn in range(solver_review.last_turn + 1):
        solver_review.seek(turn)
        manual_review.seek(turn)
        assert solver_review.state == manual_review.state
        assert solver_review.board_view == manual_review.board_view
    assert play.progress.display_score == manual.progress.display_score == result.score
    assert play.progress.display_score == Game().score(problem, actions)

    play.restart()
    assert play.progress.session.problem is result.problem
    assert (
        play.progress.session.history == ()
        and play.progress.effects is None
        and not play.progress.finished
    )
    assert play.solver_elapsed_sec == 0.12
    play.update(0.66)
    assert play.progress.state.turn == 1
    assert play.progress.session.history[0][0] == actions[0]
