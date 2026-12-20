# ゲームの Python API

ソルバー作成に使用する公開 API を説明します。ゲームの処理順、採点条件、提出方法は [ルールブック](rulebook.md) を参照してください。

## ソルバーの基本形

参加者向けの型と方向定数は `game_solver.game` からインポートできます。

`Solver` を継承したクラスに `solve(problem: Problem)` を実装し、初期状態からゲーム終了までの操作を実行順に返します。

例えば全ターンで待機するソルバーは次のように書けます。

```python
from game_solver.game import Action, Problem, Solver, Wait


class WaitSolver(Solver):
    def solve(self, problem: Problem) -> list[Action]:
        return [Wait() for _ in range(problem.turn_limit)]
```

このコードを `solvers/my_solver.py` に保存すると、[対戦コマンドと GUI のソルバー再生](commands.md) で実行できます。

## オブジェクトの関係

| オブジェクト | 役割 |
| --- | --- |
| `Game` | seed から問題を生成し、操作列を公式採点する |
| `Problem` | 初期盤面、施設の設定、総ターン数を保持する |
| `Cell` | 盤面の1マスを表す型。発電所、配線、施設、空白のいずれか |
| `Solver` | 1つの問題を受け取り、終了までの操作列を返す抽象クラス |
| `GameEngine` | 状態の初期化、合法手の列挙、状態遷移、得点計算を提供する |
| `State` | あるターンの配線方向、蓄電残量、初回通電記録、累積得点を保持する |
| `Action` | 1ターンに行う操作。`Rotate` または `Wait` |

ソルバーの探索における基本的な処理の流れは次のとおりです。

1. `solve()` に渡された `Problem` から `GameEngine` を作成する。
2. `engine.initial_state()` で初期状態を取得する。
3. `engine.legal_actions(state)` で合法手を取得する。
4. `engine.apply_action(state, action)` で各操作の結果を調べ、次の状態を選ぶ。
5. 選んだ操作を記録し、ゲーム終了まで繰り返す。
6. 全ターン分の操作列を返す。

`GameEngine` は問題の固定情報を保持します。探索中の `State` と操作列はソルバー自身で管理します。入力状態を変えずに新しい状態を取得できるため、同一状態から複数の操作を比較できます。

## Problem（問題）

`Problem` はプレイ中に変化しない情報を持つ不変のデータクラスです。

### フィールド

| フィールド | 型 | 内容 |
| --- | --- | --- |
| `board` | `tuple[tuple[Cell, ...], ...]` | 初期盤面。座標 `(x, y)` のマスは `board[y][x]` |
| `width` | `int` | 盤面の幅 |
| `height` | `int` | 盤面の高さ |
| `turn_limit` | `int` | 総ターン数 |
| `battery_positions` | `tuple[tuple[int, int], ...]` | すべての蓄電施設の座標 |
| `emergency_positions` | `tuple[tuple[int, int], ...]` | すべての緊急施設の座標 |

座標の原点は盤面左上で、右方向に x、下方向に y が増加します。施設座標のタプルは y、次に x の昇順（行優先）です。

### コンストラクタとメソッド

| 呼び出し | 戻り値 | 内容 |
| --- | --- | --- |
| `Problem(board, turn_limit)` | `Problem` | 独自の問題を作成する。幅、高さ、施設座標は盤面から計算される |
| `problem.visualize()` | `str` | 初期盤面と施設の設定をプレーンテキストで返す |

独自の問題を作成する場合は、長方形の空でない盤面、正の総ターン数、1つ以上の発電所と施設が必要です。不正な設定では `ValueError` が発生します。

競技用の問題は `solve(problem)` に渡されるため、ソルバー内で生成する必要はありません。開発中に特定の seed の問題を調べるには、後述の `Game.create_problem()` を使用できます。

## Cell（盤面のマス）

`Cell` は以下の5種類のクラス、または空白を表す `None` の型別名です。それぞれのクラスは不変のデータクラスです。

| クラス・値 | 用途 |
| --- | --- |
| `PowerPlant()` | 発電所。フィールドなし |
| `Wire(initial_mask)` | 配線 |
| `Facility(points)` | 通常施設 |
| `BatteryFacility(points, capacity)` | 蓄電施設 |
| `EmergencyFacility(points, deadline, bonus)` | 緊急施設 |
| `None` | 空白 |

### フィールド一覧

| クラス | フィールド | 型 | 内容 |
| --- | --- | --- | --- |
| `Wire` | `initial_mask` | `int` | 初期の接続マスク |
| `Facility` | `points` | `int` | 通電1ターン当たりの基本点 |
| `BatteryFacility` | `points` | `int` | 稼働1ターン当たりの基本点 |
| `BatteryFacility` | `capacity` | `int` | 最大蓄電容量（1〜255） |
| `EmergencyFacility` | `points` | `int` | 通電1ターン当たりの基本点 |
| `EmergencyFacility` | `deadline` | `int` | 復旧期限のターン番号（期限当日を含む） |
| `EmergencyFacility` | `bonus` | `int` | 期限内の初回通電で得られるボーナス |

基本点と復旧ボーナスは正の整数です。復旧期限は1以上、総ターン数以下です。それぞれの施設クラスは独立しており、蓄電施設と緊急施設は `Facility` を継承していません。

### 盤面を走査する例

```python
from game_solver.game import BatteryFacility, EmergencyFacility, Game, Wire

problem = Game().create_problem(42)

for y, row in enumerate(problem.board):
    for x, cell in enumerate(row):
        if isinstance(cell, Wire):
            print(x, y, "配線", cell.initial_mask)
        elif isinstance(cell, BatteryFacility):
            print(x, y, "蓄電施設", cell.points, cell.capacity)
        elif isinstance(cell, EmergencyFacility):
            print(x, y, "緊急施設", cell.points, cell.deadline, cell.bonus)
```

`Wire.initial_mask` は初期方向を表します。ゲーム進行後の向きは `State.wire_masks` から取得します。

## 配線マスク

配線の接続口は、上下左右の各方向を1ビットとする4ビットの整数で表します。方向定数をビット OR 演算子 `|` で組み合わせます。

| 定数 | ビット | 10進数 |
| --- | --- | ---: |
| `UP` | `0b0001` | 1 |
| `RIGHT` | `0b0010` | 2 |
| `DOWN` | `0b0100` | 4 |
| `LEFT` | `0b1000` | 8 |

例えば横向きの直線は `LEFT | RIGHT`（10）、上と右に接続口を持つ L 字は `UP | RIGHT`（3）です。

```python
from game_solver.game import DOWN, RIGHT, UP, Wire

wire = Wire(UP | RIGHT)

assert wire.initial_mask == 3
assert wire.initial_mask & UP
assert not wire.initial_mask & DOWN
```

`game_solver.game.wire` には次の補助関数があります。各関数には整数のマスクを渡します。

| 関数 | 戻り値 | 内容 |
| --- | --- | --- |
| `wire_orientations(mask)` | `tuple[int, ...]` | 同じ形状で取り得る向き。現在の向きも含む |
| `is_wire_mask(mask)` | `bool` | 有効な配線マスクか判定する |
| `same_wire_shape(first, second)` | `bool` | 回転のみで同じ向きにできる形状か判定する |

有効なマスクの一覧は [回転操作の指定](rulebook.md#回転操作の指定) を参照してください。

## Action（操作）

`Action` は `Rotate | Wait` の型別名です。各操作は1ターンを消費します。

### Rotate

指定座標の配線を指定した方向へ回転させます。

| フィールド | 型 | 内容 |
| --- | --- | --- |
| `x` | `int` | 対象配線の x 座標 |
| `y` | `int` | 対象配線の y 座標 |
| `orientation` | `int` | 回転後の接続マスク |

`orientation` は回転後の向きを直接指定する値です。例えば縦向きの直線を横向きにする場合は `Rotate(x, y, LEFT | RIGHT)` とします。現在と同じ向きや形状の異なるマスクは不正手です。

### Wait

`Wait()` は配線を変更せずに1ターン進めます。フィールドはありません。

いずれの操作も不変のデータクラスです。

## State（状態）

`State` は特定のターンの状態を表す不変のデータクラスです。

### フィールド

| フィールド | 型 | 内容 |
| --- | --- | --- |
| `wire_masks` | `bytes` | 全マスの現在の配線方向。配線以外のマスは0 |
| `battery_charge` | `bytes` | 各蓄電施設の得点処理後の残量 |
| `emergency_ever_powered` | `bytes` | 各緊急施設の初回通電記録。未通電は0、通電記録ありは1 |
| `turn` | `int` | 得点処理を完了したターン数 |
| `total_score` | `int` | 完了したターンの累積得点 |

`wire_masks` は行優先の一次元配列です。座標 `(x, y)` に対応する添字は `y * problem.width + x` です。

蓄電残量と緊急施設の初回通電記録は、それぞれ `problem.battery_positions` と `problem.emergency_positions` の添字順に対応します。

### フィールドの利用例

```python
from game_solver.game import Game, GameEngine

problem = Game().create_problem(42)
engine = GameEngine(problem)
state = engine.initial_state()

# 座標 (2, 3) の現在の配線マスク
mask = state.wire_masks[3 * problem.width + 2]

# 各蓄電施設の座標と残量
for (x, y), charge in zip(problem.battery_positions, state.battery_charge):
    print(x, y, charge)

# 各緊急施設の座標と初回通電記録
for (x, y), ever_powered in zip(
    problem.emergency_positions, state.emergency_ever_powered
):
    print(x, y, bool(ever_powered))

print("残りターン数:", problem.turn_limit - state.turn)
```

初回通電記録は期限内のボーナス獲得可否とは別の情報です。期限後の通電でも1になります。

状態は公式エンジンの `initial_state()` または `apply_action()` を使用して取得してください。同一の問題から生成した状態を使います。

## GameEngine（公式エンジン）

`GameEngine(problem)` で問題に対応するエンジンを作成します。

### フィールド

| フィールド | 型 | 内容 |
| --- | --- | --- |
| `problem` | `Problem` | エンジンが扱う固定の問題 |

### メソッド

| メソッド | 戻り値 | 内容 |
| --- | --- | --- |
| `initial_state()` | `State` | 得点処理前の初期状態 |
| `legal_actions(state)` | `tuple[Action, ...]` | 合法手のタプル。終了状態では空 |
| `is_legal_action(state, action)` | `bool` | 操作が合法か判定する。終了状態では常に偽 |
| `apply_action(state, action)` | `State` | 一手を適用し、得点処理を終えた新しい状態を返す |
| `is_terminal(state)` | `bool` | 規定ターンを消化したか判定する |
| `score(state)` | `int` | 現在の累積得点 |
| `powered_cells(state)` | `frozenset[tuple[int, int]]` | 発電所と、そこから通電している配線・施設の座標 |

`apply_action()` は入力状態を変更しません。不正手や終了後の操作では `ValueError` が発生します。

`powered_cells()` には蓄電だけで稼働する施設を含みません。蓄電施設の状態は通電先と蓄電残量の両方から判断できます。

### 一手の結果を比較する例

小さな盤面を用意し、発電所から施設への配線を横向きに変更した場合と待機した場合の得点を比較します。

```text
初期盤面： 発電所  │  施設（基本点3）
回転後：   発電所  ─  施設
```

```python
from game_solver.game import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    Facility,
    GameEngine,
    PowerPlant,
    Problem,
    Rotate,
    Wait,
    Wire,
)

problem = Problem(
    board=((PowerPlant(), Wire(UP | DOWN), Facility(points=3)),),
    turn_limit=3,
)
engine = GameEngine(problem)
state = engine.initial_state()

rotate = Rotate(1, 0, LEFT | RIGHT)
assert engine.is_legal_action(state, rotate)

rotated = engine.apply_action(state, rotate)
waited = engine.apply_action(state, Wait())

assert rotated.turn == waited.turn == 1
assert rotated.total_score == 3
assert waited.total_score == 0
assert (2, 0) in engine.powered_cells(rotated)
assert state.turn == 0
assert state.total_score == 0
```

このように同一の初期状態から2つの独立した次状態を作れます。探索時には次状態をさらに `apply_action()` へ渡すことで複数ターン先の結果を調べられます。

1ターンの獲得得点は `next_state.total_score - state.total_score` で計算できます。

## Solver（ソルバー）

| メソッド | 戻り値 | 内容 |
| --- | --- | --- |
| `solve(problem: Problem)` | `Sequence[Action]` | 初期状態から終了までの操作列 |

`Solver` は抽象クラスです。参加者はこのクラスを継承して `solve()` を実装します。戻り値にはリストやタプルを使用できます。

### 貪欲法の実装例

各ターンで全合法手を評価し、直後の累積得点が最も高い操作を選ぶ簡単な戦略です。

```python
from game_solver.game import Action, GameEngine, Problem, Solver


class MySolver(Solver):
    def solve(self, problem: Problem) -> list[Action]:
        engine = GameEngine(problem)
        state = engine.initial_state()
        actions: list[Action] = []

        while not engine.is_terminal(state):
            # 現在の状態から各合法手を適用し、操作と次状態の組を作る。
            candidates = [
                (action, engine.apply_action(state, action))
                for action in engine.legal_actions(state)
            ]

            # 得点が最大の操作と次状態を選ぶ。
            action, state = max(
                candidates, key=lambda candidate: candidate[1].total_score
            )
            actions.append(action)

        return actions
```

操作列にはシミュレーション中に検討したすべての操作を入れる必要はありません。実際に選択した操作だけをターン順に追加してください。

## Game（問題生成と採点）

開発時には `Game` を使って問題を取得し、自作ソルバーの操作列を公式ルールで採点できます。

| メソッド | 戻り値 | 内容 |
| --- | --- | --- |
| `create_problem(seed: int)` | `Problem` | 現在の競技設定に従い問題を生成する |
| `score(problem, actions)` | `int` | 操作列を初期状態から適用し、最終得点を算出する |

同一の版・実行環境・seed では同じ問題を再現できます。`score()` は不正手や手数の過不足がある場合に `ValueError` を送出します。

### 自作ソルバーの採点例

上記の `MySolver` を `solvers/my_solver.py` に保存している場合、リポジトリルートに作成した検証用の Python スクリプトから次のように呼び出せます。

```python
from game_solver.game import Game
from solvers.my_solver import MySolver

game = Game()
problem = game.create_problem(42)
actions = MySolver().solve(problem)

assert len(actions) == problem.turn_limit
print(game.score(problem, actions))
```

制限時間を含めた対戦の確認には [arena.py の使い方](commands.md#ソルバーを対戦させる) を参照してください。
