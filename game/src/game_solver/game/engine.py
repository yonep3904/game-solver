"""問題生成と、採点と参加者の探索に共通の公式ルールを提供する。"""

from __future__ import annotations

from .action import Action
from .problem import Problem
from .state import State


class GameEngine:
    """問題生成、状態遷移、得点計算を定義する公式エンジン。

    進行中の状態は呼び出し側が保持する。参加者は直接利用でき、
    独自エンジンの遷移と得点を検証する際にも参照できる。
    """

    @staticmethod
    def create_problem(seed: int) -> Problem:
        """公式の盤面生成ルールに従い、同じ seed から同じ問題を生成する。"""
        raise NotImplementedError

    def __init__(self, problem: Problem) -> None:
        """状態間で共有する固定の問題情報を受け取る。"""
        self.problem = problem

    def initial_state(self) -> State:
        """得点処理を行う前の初期状態を返す。"""
        raise NotImplementedError

    def legal_actions(self, state: State) -> tuple[Action, ...]:
        """合法手を列挙する。終了状態では空のタプルを返す。"""
        raise NotImplementedError

    def is_legal_action(self, state: State, action: Action) -> bool:
        """指定された手が合法か判定する。終了状態では常に偽を返す。"""
        raise NotImplementedError

    def apply_action(self, state: State, action: Action) -> State:
        """一手を適用し、得点処理後の新しい状態を返す。

        入力の状態と操作は変更しない。

        Raises:
            ValueError: 操作が合法でない場合。
        """
        raise NotImplementedError

    def is_terminal(self, state: State) -> bool:
        """規定ターンを消化したか判定する。"""
        raise NotImplementedError

    def score(self, state: State) -> int:
        """状態に記録された現在の累積得点を返す。"""
        raise NotImplementedError
