# ゲームの Python API

参加者向けの型と方向定数は `game_solver.game` からインポートできます。ゲームの処理順と採点条件は [ゲームのルール](ゲームのルール.md) を参照してください。

## ソルバーを書く

`Solver.solve(problem)` は実行順の `Sequence[Action]` を返します。例えば、全ターン待機するソルバーは次のように書けます。

```python
from game_solver.game import Action, Problem, Solver, Wait


class WaitSolver(Solver):
    """すべてのターンで待機する。"""

    def solve(self, problem: Problem) -> list[Action]:
        """総ターン数と同じ個数の待機操作を返す。"""
        return [Wait() for _ in range(problem.turn_limit)]
```

## 問題と操作

`Problem` は試合中に共有する不変のデータです。`board[y][x]` は行優先の二重タプルで、`width`・`height`・`turn_limit` で盤面寸法と総ターン数を取得できます。

| マスの値 | 内容 |
| --- | --- |
| `None` | 空白 |
| `PowerPlant()` | 発電所 |
| `Wire(initial_mask)` | 初期の接続マスクを持つ配線 |
| `Facility(points)` | 通常施設 |
| `BatteryFacility(points, capacity)` | 蓄電施設。容量は1〜255 |
| `EmergencyFacility(points, deadline, bonus)` | 緊急施設。期限はターン番号 |

`battery_positions` と `emergency_positions` は、それぞれの施設の `(x, y)` を、`y`、次に `x` の昇順で並べたタプルです。`Problem.visualize()` は初期盤面と施設設定のプレーンテキストを返します。

| 操作 | 内容 |
| --- | --- |
| `Rotate(x, y, orientation)` | 指定座標の配線を回す。`orientation` は回転後の接続マスク |
| `Wait()` | 配線を変更せずに1ターン進める |
| `Action` | `Rotate \| Wait` の型別名 |

例えば横向きの直線の接続マスクは `LEFT | RIGHT` です。この値は操作後の向きを表します。 [接続マスクの一覧](ソルバー提出と対戦.md#回転操作の指定)整数マスクの補助関数は `game_solver.game.wire` にあり、`wire_orientations(mask)` は現在の向きも含めて同じ形状の候補を返します。

## 状態と探索

`State` は不変です。エンジンには同じ問題の初期化・状態遷移で得た状態を渡してください。

| フィールド | 内容 |
| --- | --- |
| `wire_masks: bytes` | 現在の向き。座標 `(x, y)` の添字は `y * problem.width + x`。配線以外のマスは0 |
| `battery_charge: bytes` | 得点処理後の蓄電残量。添字順は `problem.battery_positions` と同じ |
| `emergency_ever_powered: bytes` | 初回通電が記録済みなら1。添字順は `problem.emergency_positions` と同じ |
| `turn: int` | 得点処理を完了したターン数 |
| `total_score: int` | 完了したターンの累積得点 |

`engine = GameEngine(problem)` で探索を開始します。

| メソッド | 内容 |
| --- | --- |
| `initial_state()` | 得点処理前の初期状態 |
| `legal_actions(state)` | 合法手のタプル。終了状態では空 |
| `is_legal_action(state, action)` | 適用できる手なら `True`。終了状態・不正手では `False` |
| `apply_action(state, action)` | 一手を適用し、得点処理を終えた新しい状態を返す。不正手は `ValueError` |
| `is_terminal(state)` | 規定ターンを消化したら `True` |
| `score(state)` | 現在の累積得点 |
| `powered_cells(state)` | 全発電所と、配線経由で通電しているマスの `(x, y)` を `frozenset` で返す。蓄電だけで稼働する施設は集合に含まれない |

`apply_action()` は入力状態を変更しないので、同じ状態から複数の手を評価できます。一手の得点は適用後と適用前の `total_score` の差です。

## 生成・採点・手動プレイ

- `Game().create_problem(seed)` は配布版の競技設定で問題を生成します。同じ版・同じ seed で同じ問題を再現できます。
- `Game().score(problem, actions)` は操作列を再生して最終得点を返します。不正手や操作列の長さが不適切な場合は `ValueError` になります。
- `GameSession(problem)` は現在の状態を保持します。`problem` と `state` を参照でき、`step(action)` で状態を進め、`legal_actions()`・`is_terminal()`・`score()` で現在の状態を調べられます。不正手では状態は更新されません。
- `GameSession.powered_cells()` は現在通電しているマスの座標 `(x, y)` の集合を返します。
- `initial_state` はプレイ開始時の状態です。`history` は確定した `(Action, State)` の組を古い順に返します。各組の状態は操作の適用後です。
- `last_transition` は直近の確定手と前後の状態を `before`、`action`、`after` として返します。操作前は `None` です。不正手や終了後の操作で確定状態と履歴は変化しません。
- `GameSession(problem, engine=engine)` では、同じ問題の既存の公式エンジンを共有できます。
