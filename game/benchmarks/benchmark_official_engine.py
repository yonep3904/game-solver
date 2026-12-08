"""競技用の初期盤面で、公式エンジンによるビーム探索の時間を測る。"""

from __future__ import annotations

from argparse import ArgumentParser
from statistics import median
from time import perf_counter

from game_solver.game import Game, GameEngine, Problem, State
from game_solver.game.constants import SOLVER_TIME_LIMIT_SEC


def _search(problem: Problem, beam_width: int) -> tuple[int, int]:
    """各層で全合法手を評価し、評価した遷移数と最後の最高得点を返す。"""

    engine = GameEngine(problem)
    beam = [engine.initial_state()]
    transitions = 0

    for _ in range(problem.turn_limit):
        # 同じターンで将来の得点処理に使う値が等しければ、高得点側を残す。
        candidates: dict[tuple[bytes, bytes, bytes], State] = {}
        for state in beam:
            for action in engine.legal_actions(state):
                child = engine.apply_action(state, action)
                transitions += 1
                key = (
                    child.wire_masks,
                    child.battery_charge,
                    child.emergency_ever_powered,
                )
                previous = candidates.get(key)
                if previous is None or child.total_score > previous.total_score:
                    candidates[key] = child

        beam = sorted(
            candidates.values(), key=lambda state: state.total_score, reverse=True
        )[:beam_width]

    return transitions, beam[0].total_score


def main(argv: list[str] | None = None) -> int:
    """指定した seed 群の盤面生成時間と探索時間を個別に表示する。"""

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--seed-start", type=int, default=0, help="最初の seed")
    parser.add_argument("-n", type=int, default=5, help="測定する盤面数")
    parser.add_argument("--beam-width", type=int, default=100, help="探索のビーム幅")
    args = parser.parse_args(argv)
    if args.n <= 0 or args.beam_width <= 0:
        parser.error("-n と --beam-width は正の整数を指定してください")

    print(
        f"beam_width={args.beam_width} "
        f"reference_time_limit_sec={SOLVER_TIME_LIMIT_SEC:g}"
    )
    print(
        "seed  board  turns  generation_s  search_s  transitions  transitions/s  score"
    )

    game = Game()
    search_times: list[float] = []
    for seed in range(args.seed_start, args.seed_start + args.n):
        started = perf_counter()
        problem = game.create_problem(seed)
        generation = perf_counter() - started

        started = perf_counter()
        transitions, score = _search(problem, args.beam_width)
        search = perf_counter() - started
        search_times.append(search)
        print(
            f"{seed:>4}  {problem.width}x{problem.height}  {problem.turn_limit:>5}  "
            f"{generation:>12.6f}  {search:>8.4f}  {transitions:>11}  "
            f"{transitions / search:>13.0f}  {score:>5}"
        )

    print(f"search_s median={median(search_times):.4f} max={max(search_times):.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
