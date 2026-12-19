# Game Solver

創造実験 2026 の配線ゲームと、ソルバーを作成・比較するための参加者向け配布リポジトリです。

停電した街で、各ターンに配線タイルを一枚回すか待機し、発電所から施設への送電を復旧します。
施設を復旧する順番や送電先を切り替える時期を工夫し、決められたターン内の累積得点を競います。
ソルバーは初期盤面を含む問題を受け取り、ゲーム終了までの操作列をまとめて返します。

現在の配布版では、暫定の盤面生成器を使って手動プレイとソルバー対戦を試せます。

## ファイル構成

| パス | 内容 |
| --- | --- |
| [`play_cui.py`](play_cui.py) | 端末でゲームを1ターンずつ遊ぶ |
| [`play_gui.py`](play_gui.py) | ネイティブ GUI で遊ぶ |
| [`visualize_solver.py`](visualize_solver.py) | ソルバーの操作列をネイティブ GUI で再生する |
| [`arena.py`](arena.py) | 同じ盤面で複数のソルバーを比較する |
| [`competition.py`](competition.py) | 運営者向けのチーム名検証・公式戦の実行・再開・順位計算 |
| [`solvers/`](solvers/) | 参加者がソルバーを書くためのひな形 |
| [`src/game_solver/`](src/game_solver/) | Python パッケージ。参加者向けの型と公式ゲームエンジンを提供する |
| [`docs/`](docs/) | 課題要件、設計、参加者向けドキュメント

## セットアップ

Python 3.13 と uv を使います。
ネイティブ拡張のビルドには C++23 対応コンパイラが必要です。
以下のコマンドは配布リポジトリのルートで実行してください。

最初に `uv sync` を実行し、ゲームと必要なパッケージをインストールします。

```sh
uv sync
```

## 基本的な使い方

**GUI で遊ぶ・ソルバーの操作を見る**

```sh
uv run python play_gui.py --seed 0
uv run python visualize_solver.py solvers/my_solver.py --seed 0
```

GUI では配線をクリックして回転を試し、Enter で確定、Space で待機します。ソルバー再生の既定は公式盤面です。`--width`、`--height`、`--turns` を指定して練習用盤面を再生できます。

**端末で遊ぶ**

```sh
uv run python play_cui.py --seed 0
```

表示された合法手の番号を入力すると、1ターン進みます。別の盤面で遊ぶには `--seed` の値を変えます。

**ソルバーを試す**

1. [提出テンプレート](solvers/template.py) を `solvers/my_solver.py` にコピーします。
2. `solve(problem)` に戦略を実装し、操作列を返します。まずは [待機するソルバーの例](docs/競技参加者用/ゲームのPython仕様.md) を参考にしてください。
3. 対戦を実行します。比較するソルバーがある場合は、同じコマンドにファイルを追加できます。

```sh
uv run python arena.py solvers/my_solver.py -n 5
```

## 本戦の運営

提出ファイルのチーム名を検証してから、共通の seed 群で公式戦を実行します。

```sh
uv run python competition.py validate submissions/team_a.py submissions/team_b.py
uv run python competition.py run submissions/team_a.py submissions/team_b.py -n 100 --seed-start 1000 --csv results.csv
```

公式戦では1試合が完了するたびに CSV に記録します。中断した場合は同じ引数に `--resume` を追加し、記録済みの試合をスキップして再開できます。別のチームや seed の試合を追加する場合は `--append` を指定します。既存のチーム名・seed の組と重なる場合は実行前にエラーになります。

本戦終了後は、予定されたすべてのチーム名と seed の範囲を指定し、CSV から順位を計算します。複数の CSV がある場合は並べて指定できます。

```sh
uv run python competition.py rank results.csv -n 100 --seed-start 1000 --teams TeamA TeamB
```

予定された試合の欠落・重複・予定外の試合がないことを検証してから順位を表示します。

## ドキュメント

- [ゲームのルール](docs/競技参加者用/ゲームのルール.md)
- [ソルバー提出と対戦](docs/競技参加者用/ソルバー提出と対戦.md)
- [ゲームの Python API](docs/競技参加者用/ゲームのPython仕様.md)
- [コマンドの使い方](docs/競技参加者用/コマンドの使い方.md)
- [VS Code での設定](docs/競技参加者用/エディタ設定.md)
