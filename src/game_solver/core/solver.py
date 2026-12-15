"""一括提出型ソルバーのインターフェースと読み込み。"""

from __future__ import annotations

import importlib.util
import sys
from abc import ABC, abstractmethod
from collections.abc import Sequence
from inspect import isabstract
from pathlib import Path


class SolverBase[ProblemT, ActionT](ABC):
    """与えられた問題に対し、プレイ全体の操作列を返すソルバー。"""

    @abstractmethod
    def solve(self, problem: ProblemT) -> Sequence[ActionT]:
        """初期状態からゲーム終了まで適用する操作を実行順に返す。"""
        ...


def load_solver[ProblemT, ActionT](
    path: Path, solver_type: type[SolverBase[ProblemT, ActionT]]
) -> SolverBase[ProblemT, ActionT]:
    """提出ファイルから、引数なしで生成できる具象ソルバーを一つ読み込む。"""

    spec = importlib.util.spec_from_file_location("_arena_submission", path)
    if spec is None or spec.loader is None:
        raise ValueError(f"Cannot load solver file: {path}")

    module = importlib.util.module_from_spec(spec)
    # ファイル内で定義された型からモジュールを参照できるようにする。
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    # 以下の条件を満たすオブジェクトを抽出する
    # 1. クラスであること
    # 2. 指定したモジュール内に直接定義されていること
    # 3. Solver クラスを継承していること
    # 4. 抽象クラスではないこと
    classes = {
        candidate
        for candidate in vars(module).values()
        if isinstance(candidate, type)
        and candidate.__module__ == spec.name
        and issubclass(candidate, solver_type)
        and not isabstract(candidate)
    }

    if len(classes) != 1:
        raise ValueError("Define exactly one concrete Solver class")

    return classes.pop()()
