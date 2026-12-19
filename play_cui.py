"""端末で配線ゲームの合法手を選んでプレイする。"""

from __future__ import annotations

import sys
from argparse import ArgumentParser, Namespace

from game_solver.cui import render_session
from game_solver.game import Game, GameSession


def parse_args(argv: list[str] | None = None) -> Namespace:
    """プレイする盤面の seed を解析する。"""

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0, help="盤面生成の seed")

    return parser.parse_args(argv)


def run(seed: int) -> int:
    """各ターンの合法手を表示し、選ばれた操作を適用する。"""

    problem = Game().create_problem(seed)
    session = GameSession(problem)
    color = sys.stdout.isatty()

    while not session.is_terminal():
        print(render_session(session, color=color))
        legal = session.legal_actions()
        for index, action in enumerate(legal):
            print(f"[{index}] {action}")

        try:
            index = int(input("番号> "))
        except EOFError:
            return 0
        except ValueError:
            print("表示された操作の番号を入力してください。")
            continue

        if 0 <= index < len(legal):
            session.step(legal[index])
        else:
            print("表示された操作の番号を入力してください。")

    print(render_session(session, color=color))
    print(f"終了。得点 {session.score()}")

    return 0


def main(args: Namespace) -> int:
    """指定された seed の手動プレイを開始する。"""

    return run(args.seed)


if __name__ == "__main__":
    raise SystemExit(main(parse_args()))
