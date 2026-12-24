# Game Solver

創造実験 2026「解かれにくいゲームを設計する」の制作物です。停電した街の配線を回転させ、限られたターン内で施設への送電を復旧する一人用パズルゲームと、そのソルバーを開発・比較するための競技基盤を提供しています。

[**ブラウザで遊ぶ**](https://game-solver-web.yonep3904.workers.dev/) · [ルールブック](docs/player/rulebook.md) · [Python API](docs/player/python-api.md) · [設計資料](docs/design/)

![配線を復旧して施設に電力を供給するゲーム画面](assets/images/gameplay.png)

## ゲームの概要

毎ターン、配線タイルを1枚回転させるか、待機します。発電所から通電した施設は毎ターン得点を生み、40ターン終了時の累積得点を競います。

- **通常施設** — 通電している間、毎ターン基本点を獲得できます。
- **蓄電施設** — 充電しておくと、送電が途絶えてもしばらく得点を獲得できます。
- **緊急施設** — 期限内に初めて通電すると、復旧ボーナスを獲得できます。

短い経路を先に復旧するか、複数施設が共有する幹線に工事手数を費やすか。蓄電残量と復旧期限を考慮し、送電先を切り替えるタイミングまで工夫することが高得点につながります。

盤面は seed から生成されます。現在の競技設定は16 × 16マス、40ターンです。開始時点で盤面の情報がすべて公開されるため、同一の問題と操作列から得点を再現できます。盤面生成とソルバーは引き続き調整しています。

## ゲームを遊ぶ

### ブラウザ版

[ゲームデモ](https://game-solver-web.yonep3904.workers.dev/) を開いてプレイできます。Python の実行環境をブラウザ内で読み込むため、別途インストールする必要はありません。

iPhone・iPad のブラウザや iMac の Safari では起動・描画に問題が確認されています。詳しくは [Web 設計書](docs/design/web.md#ブラウザの互換性と対応方針) を参照してください。

### デスクトップ版

リポジトリを取得し、ルートディレクトリで以下のコマンドを実行します。Python 3.13、uv、C++23 対応コンパイラが必要です。

```sh
uv sync
uv run python scripts/prepare-fonts.py
uv run python play_gui.py
```

フォントの準備は初回のみ必要です。省略すると端末のフォントで起動します。

タイトル画面で seed を指定して開始できます。空欄の場合はランダムな盤面になります。特定の盤面で遊ぶ場合は次のように起動することもできます。

```sh
uv run python play_gui.py --seed 42
```

| 操作 | キーボード |
| --- | --- |
| 配線の選択 | 十字キー |
| 回転候補の切り替え | Tab |
| 回転の確定 | Enter |
| 待機 | Space |
| 回転候補の取消 | Esc |
| 効果音の切り替え | M |

マウスでも配線の選択と回転ができます。回転候補を試している間はターンが進まないため、通電状態や獲得見込みを確認しながら操作できます。詳しくは [コマンドの使い方](docs/player/commands.md) を参照してください。

## ソルバーを作る

### 1. ソルバーを実装する

[提出テンプレート](solvers/template.py) を `solvers/my_solver.py` にコピーし、`Solver.solve(problem)` を実装します。

ソルバーは初期盤面を含む `Problem` を受け取り、最終ターンまでの操作列を実行順に返します。例えば、全ターンで待機するソルバーは次のように書けます。

```python
from game_solver.game import Action, Problem, Solver, Wait


class MySolver(Solver):
    """すべてのターンで待機するソルバー。"""

    def solve(self, problem: Problem) -> list[Action]:
        """総ターン数と同じ個数の待機操作を返す。"""
        return [Wait() for _ in range(problem.turn_limit)]
```

配線の情報、合法手の列挙、状態遷移のシミュレーションなど、ソルバーの開発に利用できる機能は [Python API](docs/player/python-api.md) にまとめています。

### 2. 対戦して得点を確認する

```sh
uv run python arena.py solvers/my_solver.py -n 5 --seed-start 0
```

seed 0〜4 の5盤面でソルバーを採点します。ソルバーファイルを複数指定することで、同じ問題に対する得点と実行時間を比較できます。競技の採点・順位付け・提出方法は [ルールブック](docs/player/rulebook.md) を参照してください。

### 3. GUI で操作列を確認する

```sh
uv run python play_gui.py --solver solvers/my_solver.py --seed 0
```

ソルバーの操作を自動再生し、施設の復旧や得点の推移を画面で確認できます。終了後は同じ操作列の再生や、ターンごとの履歴閲覧も可能です。

## 作成者のソルバー

[ソルバーの実装](src/game_solver/solvers/) には、異なる考え方でゲームを解く5種類のソルバーを用意しています。

| ソルバー | 戦略 |
| --- | --- |
| RandomSolver | 合法手を無作為に選ぶ |
| GreedySolver | 直後の得点が最大となる手を選ぶ |
| PathGreedySolver | 施設への復旧経路と期待収益を評価する |
| RolloutSolver | 確率的なプレイを終局まで繰り返し、有望な操作を評価する |
| StrategicBeamSolver | 現在の得点と将来価値に基づいて複数の操作列を探索する |

各ソルバーの戦略、実装、比較実験については [ソルバー設計書](docs/design/solvers.md) を参照してください。課題への提出対象となる3本は、盤面生成と戦略の改善・比較実験を踏まえて選定します。

## ドキュメント

### 競技参加者向け

| 資料 | 内容 |
| --- | --- |
| [ルールブック](docs/player/rulebook.md) | ゲームルール、競技規定、制限時間、採点・順位付け、提出方法 |
| [Python API](docs/player/python-api.md) | ソルバーの実装に使用できる型・メソッドと具体例 |
| [コマンドの使い方](docs/player/commands.md) | GUI プレイ、ソルバー再生、対戦の実行方法 |

### ゲーム作成者・競技運営者・教員向け

| 資料 | 内容 |
| --- | --- |
| [課題要件](docs/requirements.md) | 課題の条件、提出物、日程、評価基準 |
| [ゲーム設計](docs/design/game.md) | ゲームルールと戦略性を生む仕組み |
| [競技設計](docs/design/competition.md) | 競技規定の設計意図、本戦の実行・集計 |
| [初期盤面生成設計](docs/design/board-generation.md) | 盤面生成アルゴリズム、検査、再現性 |
| [ソルバー設計](docs/design/solvers.md) | 各ソルバーの戦略、比較実験 |
| [GUI 設計](docs/design/gui.md) | 画面構成、操作、演出、ビジュアライザ |
| [Web 設計](docs/design/web.md) | ブラウザ版の技術構成、互換性、配信 |
| [紹介動画の要件](docs/design/video.md) | 動画の提出要件 |
| [提出資料](docs/submission/) | 課題の提出資料 |
| [教員配布資料](docs/handouts/) | 課題説明、ルーブリック、補足事項 |
| [アーキテクチャ](docs/architecture.md) | 全体構成、モジュールの責務、実行と検証 |
| [AGENTS.md](AGENTS.md) | 立場に応じた資料の参照先と開発ガイド |
| [コーディング規約](docs/development/coding-conventions.md) | ゲーム作成者・競技運営者向けの実装規約 |
| [Node.js の開発環境](docs/development/node-setup.md) | 学校端末などでの Node.js・pnpm の導入方法 |

## 技術構成

ゲーム本体・ソルバー・競技基盤は Python 3.13 と uv を使用します。GUI には Arcade と Pyglet を利用しています。C++23 と pybind11 によるネイティブ拡張のビルド基盤も用意しています。

ブラウザ版は Astro、TypeScript、Pyodide、WebGL を使用し、同じ Python ゲームエンジンと GUI をブラウザ内で実行します。静的サイトは Cloudflare Workers に配信します。

詳しいディレクトリ構成や依存関係は [アーキテクチャ](docs/architecture.md) を参照してください。Web の開発方法は [Web README](web/README.md) に記載しています。

## ライセンス

[MIT License](LICENSE)
