"""手動プレイとソルバ再生が共有する確定状態と演出。"""

from game_solver.game import Action, GameEngine, GameSession, Problem, State
from game_solver.game.wire import WireMask

from .board_analysis import BoardAnalysis, PowerChange
from .board_view import BoardView, WirePose
from .rotation import Rotation
from .turn_effects import PointEvent, TurnEffects


class PlayProgress:
    """公式の手を確定し、共通の盤面表示とターン演出を管理する。"""

    def __init__(self, problem: Problem) -> None:
        """指定盤面のセッションと表示状態を初期化する。"""

        self._engine = GameEngine(problem)
        self.analysis = BoardAnalysis(self._engine)
        self._battery_slots = {
            pos: slot for slot, pos in enumerate(problem.battery_positions)
        }

        self._emergency_slots = {
            pos: slot for slot, pos in enumerate(problem.emergency_positions)
        }

        self.restart()

    def restart(self) -> None:
        """同じ盤面の確定状態と演出を初手へ戻す。"""

        self.session = GameSession(self._engine.problem, engine=self._engine)
        self.effects: TurnEffects | None = None
        self.display_score = 0
        self._rotations: dict[tuple[int, int], Rotation] = {}

    @property
    def problem(self) -> Problem:
        """現在のセッションが使う盤面を返す。"""

        return self.session.problem

    @property
    def state(self) -> State:
        """公式に確定している現在の状態を返す。"""

        return self.session.state

    @property
    def ready(self) -> bool:
        """プレイ中で、次の操作を受け付けられるかを返す。"""

        return self.effects is None and not self.session.is_terminal()

    @property
    def finished(self) -> bool:
        """最終手の確定と演出がともに完了したかを返す。"""

        return self.session.is_terminal() and self.effects is None

    def preview_action(self, action: Action) -> State:
        """履歴を変更せず、現在の確定状態から一手を試す。"""

        return self._engine.apply_action(self.state, action)

    def board_view(
        self,
        preview: State | None = None,
        preview_position: tuple[int, int] | None = None,
        cursor_position: tuple[int, int] | None = None,
    ) -> BoardView:
        """描画対象の盤面と、現在の表示角度をまとめて返す。"""

        if self.effects is not None:
            transition = self.session.last_transition
            assert transition is not None
            before, after = transition.before, transition.after
        else:
            before = self.state
            after = preview if preview is not None else before

        return BoardView(
            self.analysis.power_diff(before, after),
            preview_position,
            cursor_position,
            preview is not None,
            before,
            after,
            self._battery_slots,
            self._emergency_slots,
            {
                pos: WirePose(rotation.mask, rotation.angle)
                for pos, rotation in self._rotations.items()
            },
        )

    def _aim(
        self,
        x: int,
        y: int,
        target: float,
        mask: WireMask,
        *,
        wrap_at: float | None = None,
    ) -> None:
        """指定マスの回転を作成するか、既存の回転に新しい目標を渡す。"""

        position = (x, y)
        rotation = self._rotations.get(position)

        if rotation is None:
            self._rotations[position] = Rotation(mask, 0, target)
        else:
            rotation.retarget(target, wrap_at=wrap_at)

    def aim_choice(
        self,
        x: int,
        y: int,
        index: int,
        choice_count: int,
    ) -> None:
        """回転候補の位置に対応する表示角度を設定する。"""

        self._aim(
            x,
            y,
            (index + 1) * 90,
            self.analysis.wire_mask(self.state, x, y),
            wrap_at=(choice_count + 1) * 90 if index == 0 else None,
        )

    def return_rotation(self, x: int, y: int) -> None:
        """指定マスの表示角度を確定状態の向きへ戻す。"""

        self._aim(x, y, 0, self.analysis.wire_mask(self.state, x, y))

    def commit(self, action: Action) -> None:
        """人間とソルバに共通の状態遷移を行い、確定演出を作る。"""

        self.session.step(action)

        transition = self.session.last_transition
        assert transition is not None  # step() の直後なので必ず存在する
        before, after = transition.before, transition.after

        diff = self.analysis.power_diff(before, after)
        distances, inflows = self.analysis.power_propagation(before, after)
        awards = self.analysis.awards(before, after)

        self.effects = TurnEffects(
            distances,
            inflows,
            awards,
            max(
                (rotation.remaining for rotation in self._rotations.values()), default=0
            ),
            has_power_loss=any(PowerChange.LOST in row for row in diff),
        )

    def update(
        self, dt: float, preview_position: tuple[int, int] | None = None
    ) -> tuple[PointEvent, ...]:
        """時刻を進め、この更新で発生した加点を時刻順に返す。"""

        for pos, rotation in list(self._rotations.items()):
            rotation.advance(dt)

            # 回転演出が完了したマスは選択中でなければ削除する
            if rotation.finished and pos != preview_position:
                del self._rotations[pos]

        return self._advance_effects(dt)

    def _advance_effects(self, dt: float) -> tuple[PointEvent, ...]:
        """確定演出を進め、表示得点に反映した加点を返す。"""

        effects = self.effects
        if effects is None:
            return ()

        events = effects.advance(dt)
        self.display_score += sum(event.award.total for event in events)

        if effects.finished:
            self.display_score = self.state.total_score
            self.effects = None

        return events
