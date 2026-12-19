"""一括提出型ソルバーのインターフェースと読み込み。"""

from __future__ import annotations

import ast
import importlib.util
import sys
import tokenize
from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence
from inspect import isabstract
from pathlib import Path

# 競技参加者用のソルバの作業ディレクトリ
SOLVER_DIR = Path(__file__).parent.parent.parent.parent / "solvers"


class SolverBase[ProblemT, ActionT](ABC):
    """与えられた問題に対し、プレイ全体の操作列を返すソルバー。"""

    @abstractmethod
    def solve(self, problem: ProblemT) -> Sequence[ActionT]:
        """初期状態からゲーム終了まで適用する操作を実行順に返す。"""
        ...


def read_solver_name(path: Path) -> str | None:
    """提出モジュールを実行せず、Docstring からチーム名を取得する。

    ファイルの読み込みやソースの解析に失敗した場合は例外を送出する。
    """

    # Python のソースファイルで指定された文字エンコーディングに従う
    with tokenize.open(path) as source:
        tree = ast.parse(source.read(), filename=str(path))

    docstring = ast.get_docstring(tree, clean=False)
    if docstring is None:
        return None

    return docstring.strip() or None


def validate_solver_names(paths: Iterable[Path]) -> dict[Path, str]:
    """提出モジュールのチーム名を検証し、全ファイルのエラーをまとめて報告する。"""

    names: dict[Path, str] = {}
    by_name: dict[str, list[Path]] = {}
    errors: list[str] = []
    for path in paths:
        try:
            name = read_solver_name(path)
        except (OSError, SyntaxError, UnicodeError) as exc:
            errors.append(f"{path}: {exc}")
            continue

        if name is None:
            errors.append(f"Missing solver name: {path}")
            continue

        names[path] = name
        by_name.setdefault(name, []).append(path)

    for name, modules in by_name.items():
        if len(modules) > 1:
            errors.append(
                f"Duplicate solver name {name!r}: {', '.join(map(str, modules))}"
            )

    if errors:
        raise ValueError("\n".join(errors))

    return names


def load_solver[ProblemT, ActionT](
    path: Path, solver_type: type[SolverBase[ProblemT, ActionT]]
) -> SolverBase[ProblemT, ActionT]:
    """提出ファイルから、引数なしで生成できる具象ソルバーを一つ読み込む。"""

    # 開発中のソルバから solvers/ 内の補助モジュールをインポートできるようにする
    solver_dir = str(SOLVER_DIR.resolve())
    if solver_dir not in sys.path:
        sys.path.insert(0, solver_dir)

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
