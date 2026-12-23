# アーキテクチャ概要

本書はゲーム作成者・競技運営者向けに、システム全体の構成と実装の責務をまとめる。競技参加者向けの、ソルバー開発に必要なルール、公開 API、実行手順を [参加者向けドキュメント（player/）](player/) で確認できる。

## システム概要

本リポジトリは、配線ゲームの公式エンジン、ソルバー開発用 API、競技基盤、人間向けのプレイヤーインタフェース、ブラウザ版の配信基盤、紹介動画の制作環境から構成される。

ゲームとソルバーの間の公開インタフェースは Python とする。手動プレイ、ソルバーの探索、競技の公式採点は共通のゲームルールを使用する。ゲームの進行と採点は、描画やアニメーション、ネットワーク通信から独立している。

競技用の成果物はリポジトリルートの uv プロジェクトとして提供する。Web は `web/` に独立した Node.js・pnpm プロジェクトを持ち、ゲーム本体と GUI の Python ソースをブラウザ上で実行する。紹介動画は `video/` に独立した Node.js・pnpm プロジェクトを持ち、Remotion で制作する。

## 全体構成

```mermaid
flowchart LR
    A[arena.py] --> C["core/<br/>競技基盤"]
    CO[competition.py] --> C
    P["solvers/<br/>参加者ソルバー"] --> API[公開 Python API]
    S["game_solver/solvers/<br/>作成者のソルバー"] --> API
    PG[play_gui.py] --> GUI["gui/<br/>GUI の進行・描画"]
    W["web/<br/>ブラウザ版"] --> GUI
    V["video/<br/>紹介動画"] --> W
    PC[play_cui.py] --> CUI["cui/<br/>端末用描画"]
    C --> G["game/<br/>ゲームルール・順位計算"]
    API --> G
    GUI --> G
    CUI --> G
```

図はパッケージと実行入口の主な利用関係を表す。`core/`、`game/`、`gui/`、`cui/` は `src/game_solver/` 内のパッケージである。公開 Python API は `game_solver.game` から提供する。競技基盤は抽象インタフェース経由でゲーム固有の問題生成・採点を利用し、ゲーム側はその抽象インタフェースを実装する。

## リポジトリ構成

| パス | 役割 |
| --- | --- |
| [src/game_solver/core/](../src/game_solver/core/) | ゲームの具体的なルールから独立した競技基盤・抽象インタフェース |
| [src/game_solver/game/](../src/game_solver/game/) | ゲーム固有のルール、状態遷移、盤面生成、採点、順位計算、公開 API |
| [src/game_solver/solvers/](../src/game_solver/solvers/) | ゲーム作成者のソルバーと探索用の共通処理 |
| [src/game_solver/gui/](../src/game_solver/gui/) | GUI とソルバービジュアライザ |
| [src/game_solver/cui/](../src/game_solver/cui/) | 端末用の盤面描画 |
| [solvers/](../solvers/) | 参加者のソルバー作業場所・提出テンプレート |
| [cpp/](../cpp/) | C++23 の実装と pybind11 による Python バインディング |
| [tests/](../tests/) | Python のテスト |
| [benchmarks/](../benchmarks/) | 公式エンジンの性能計測 |
| [scripts/](../scripts/) | Python・C++ の環境構築、ビルド、検証、型スタブ生成 |
| [web/](../web/) | ブラウザ版のサイト、ビルド、配信 |
| [video/](../video/) | Remotion による紹介動画の制作・レンダリング |
| [docs/](.) | 課題要件、設計書、参加者向け仕様、配布資料、提出資料 |
| [kit/](../kit/) | 教員から配布された参考実装 |

### 実行の入口

| スクリプト | 用途 |
| --- | --- |
| [play_gui.py](../play_gui.py) | 人間向け GUI とソルバーの操作列再生 |
| [play_cui.py](../play_cui.py) | 端末上の手動プレイ |
| [arena.py](../arena.py) | 開発用の複数ソルバー対戦、統計、順位表示 |
| [competition.py](../competition.py) | 本戦の提出検証、実行、再開、記録の結合、順位計算 |

利用方法は [参加者向けコマンドの使い方](player/commands.md) と [競技設計書](design/competition.md) を参照する。

## ゲームエンジンと公開 API

公開 API は `game_solver.game` から提供する。

| モジュール | 主な型・処理 |
| --- | --- |
| [problem.py](../src/game_solver/game/problem.py) | `Problem`、施設・配線・発電所の型、固定情報の検証 |
| [action.py](../src/game_solver/game/action.py) | `Action`、`Rotate`、`Wait` |
| [state.py](../src/game_solver/game/state.py) | `State`。配線の向き、蓄電残量、初回通電記録、経過ターン数、累積得点 |
| [wire.py](../src/game_solver/game/wire.py) | 接続方向を表すビットマスク、配線形状、回転候補 |
| [engine.py](../src/game_solver/game/engine.py) | `GameEngine`。合法手、状態遷移、通電判定、施設の得点処理 |
| [generation.py](../src/game_solver/game/generation.py) | seed に基づく競技用・開発用の盤面生成 |
| [game.py](../src/game_solver/game/game.py) | `Game`。競技基盤向けの問題生成と操作列の公式採点 |
| [session.py](../src/game_solver/game/session.py) | `GameSession`。一局の現在状態、手動操作、履歴 |
| [solver.py](../src/game_solver/game/solver.py) | `Solver`。参加者が継承する公開ソルバー型 |
| [codec.py](../src/game_solver/game/codec.py) | `WiringActionCodec`。公式操作と JSON 値の変換 |
| [ranking.py](../src/game_solver/game/ranking.py) | 配線ゲーム固有の競技順位の計算 |
| [constants.py](../src/game_solver/game/constants.py) | 競技盤面の寸法・ターン数、時間枠、抽選用 seed |

`Problem` は開始時に公開する固定情報、`State` は各ターンの状態、`Action` は1ターンに適用する操作を表す。いずれも不変のデータとして扱う。

`GameEngine` は問題に対応する固定情報と通電判定のキャッシュを保持する。進行中の状態は呼び出し側が管理し、`apply_action(state, action)` で新しい状態を取得する。これにより、同一状態から複数の分岐を探索できる。

`Game` は固定の競技設定で問題を生成し、提出操作列を `GameEngine` で再生・採点する。`GameSession` は同じエンジンを用いて一手ずつ確定し、その履歴を管理する。

ゲームルールの詳細は [ゲーム設計書](design/game.md)、盤面生成は [初期盤面生成設計](design/board-generation.md)、公開型・メソッドの契約は [Python API](player/python-api.md) を参照する。

## ソルバー

ソルバーは `Solver.solve(problem)` を実装し、初期状態からゲーム終了までの操作列を返す。

`solvers/` は参加者の開発用ディレクトリとし、ゲーム作成者の戦略実装は `src/game_solver/solvers/` に配置する。公式エンジンを直接使用する戦略と、探索専用の盤面表現・状態遷移を利用する戦略を実装している。探索用の実装にかかわらず最終得点は公式エンジンで計算する。

各戦略の説明と評価は [ソルバー設計書](design/solvers.md) を参照する。

## 競技基盤

`game_solver.core` はゲームの具体的なルールへの依存を持たない。ゲーム固有の問題・状態・操作の型は型パラメータで受け取り、抽象インタフェースを介して処理する。

| モジュール | 責務 |
| --- | --- |
| [game.py](../src/game_solver/core/game.py) | `GameBase`。問題生成と公式採点の契約 |
| [solver.py](../src/game_solver/core/solver.py) | `SolverBase`、提出モジュールの名前検証・読み込み |
| [session.py](../src/game_solver/core/session.py) | `GameSessionBase`。状態と操作履歴の管理 |
| [match.py](../src/game_solver/core/match.py) | ソルバーの解答時間計測と操作列の採点 |
| [official_match.py](../src/game_solver/core/official_match.py) | 子プロセスでの提出実行、時間超過の検出、親プロセスでの採点 |
| [codec.py](../src/game_solver/core/codec.py) | プロセス間で操作を転送するための変換契約 |
| [arena.py](../src/game_solver/core/arena.py) | 同一 seed 群に対する複数ソルバーの実行 |
| [records.py](../src/game_solver/core/records.py) | 試合記録、CSV の読み書き・検証・統計 |

### 公式対戦のデータフロー

```mermaid
sequenceDiagram
    participant CLI as arena.py / competition.py
    participant Parent as 親プロセス
    participant Game as Game / GameEngine
    participant Child as ソルバーの子プロセス
    CLI->>Parent: 提出ファイル・seed・制限時間
    Parent->>Game: create_problem(seed)
    Game-->>Parent: Problem
    Parent->>Child: Problem・ソルバーファイル
    Child->>Child: モジュールのロード・インスタンス化
    Child-->>Parent: 準備完了
    Child->>Child: solve(problem)・操作列の具体化
    Child-->>Parent: 操作列（JSON）・解答時間
    Parent->>Game: score(problem, actions)
    Game-->>Parent: 最終得点
    Parent-->>CLI: MatchRecord
    CLI->>CLI: 記録・集計・順位計算
```

ソルバーは試合ごとに新しい子プロセスで実行する。準備・解答の時間枠は別々に監視し、時間超過時は子プロセスを停止する。操作列は変換契約に従って親プロセスで復元し、公式エンジンが合法性と手数を検証する。

ゲーム固有の順位計算は `game/ranking.py` が担当し、試合記録の読み込みと整合性検証は競技基盤が担当する。

時間枠、判定、順位付け、本戦運営は [競技設計書](design/competition.md) を参照する。

## GUI とプレイヤーインタフェース

GUI は Arcade と Pyglet を使用し、ゲームエンジンに基づくプレイ進行と描画を分けて実装する。

| パス | 責務 |
| --- | --- |
| [gui/logic/](../src/game_solver/gui/logic/) | 手動プレイとソルバー再生の進行、状態の表示用解析、回転・ターン演出の時刻、履歴 |
| [gui/presentation/](../src/game_solver/gui/presentation/) | Arcade の画面遷移、入力、盤面・サイドバー・演出の描画、音声 |
| [cui/renderer.py](../src/game_solver/cui/renderer.py) | 端末用の盤面のテキスト表示 |

手動プレイとソルバー再生は `PlayProgress` を通じて共通の `GameSession`、盤面表示、ターン演出の処理を利用する。ソルバーの自動再生では、事前に競技基盤の `run_match()` で採点した操作列を再生する。

描画用の通電差分や施設別の加点、光の伝搬順序は GUI のロジック側で計算する。描画や演出の経過時間は公式エンジンの状態遷移に影響しない。

詳しい画面構成と実装の責務は [GUI 設計書](design/gui.md) を参照する。

## Web

Web プロジェクトは Astro、TypeScript、Pyodide を使用する。

ブラウザ版のビルド時には `src/game_solver/` の Python ソースを ZIP にまとめ、Astro が生成した静的サイトとともに配信する。ブラウザ上で Pyodide、Arcade と必要な依存パッケージを読み込み、同じゲームエンジンと GUI を起動する。

`web/public/game/start.py` はブラウザ固有の描画、タイマー、音声処理の互換性に関する補正を担当する。

Web の構成、技術選定、デプロイ、ブラウザ互換性は [Web 設計書](design/web.md) を参照する。開発コマンドは [Web README](../web/README.md)、Web 固有の開発指示は [web/AGENTS.md](../web/AGENTS.md) に記載する。

## 紹介動画

動画プロジェクトは Remotion、React、TypeScript を使用する。Playwright を用いて Web 版ゲームの状態取得 API とキー操作による素材生成を自動化し、Mediabunny で録画の実測メタデータを取得する。現在は素材生成・編集の基盤を整備した段階である。

| パス | 役割 |
| --- | --- |
| [video/src/](../video/src/) | Remotion のエントリーポイント、コンポジション、動画の描画処理 |
| [video/src/assets/](../video/src/assets/) | 撮影素材とメタデータの読み込み・検証、編集用フレーム区間の変換 |
| `video/public/` | 動画制作で使用する静的素材 |
| [video/scripts/](../video/scripts/) | Web サーバーの起動・停止、素材生成、CI・開発用スクリプト |
| [video/scripts/capture/](../video/scripts/capture/) | 撮影シナリオ、ブラウザの管理、ゲーム操作、撮影と録画 |
| [video/biome-plugins/](../video/biome-plugins/) | Remotion 固有の静的解析ルール |
| [video/remotion.config.ts](../video/remotion.config.ts) | Remotion のビルド・レンダリング設定 |

動画の要件は [紹介動画の要件](design/video.md)、開発手順は [Video README](../video/README.md) を参照する。

## ネイティブ拡張

C++23 と pybind11 による高速化のためのビルド基盤を用意している。現時点で C++ の実装はサンプルのみであり、公式エンジンと自作ソルバーは Python で動作する。

| パス | 役割 |
| --- | --- |
| [cpp/include/](../cpp/include/) | C++ のヘッダ |
| [cpp/src/](../cpp/src/) | C++ 実装 |
| [cpp/src/bindings.cpp](../cpp/src/bindings.cpp) | Python へのバインディング |
| [CMakeLists.txt](../CMakeLists.txt) | C++ ライブラリ、Python 拡張モジュールのビルド |
| [pyproject.toml](../pyproject.toml) | Python パッケージと scikit-build-core の設定 |
| [src/game_solver/_core.pyi](../src/game_solver/_core.pyi) | ネイティブ拡張の Python 型スタブ |
| [scripts/generate-stub.sh](../scripts/generate-stub.sh) | ネイティブ拡張の型スタブの生成 |

ネイティブ拡張は `game_solver._core` としてインストールされる。今後 C++ による高速化を行う場合も、参加者が使用する公開 API は Python で提供する。ブラウザ版で共有する処理の互換性と、Python 版・高速化版の公式ルールの一致を考慮する。

## テストと CI/CD

ゲーム側は [scripts/ci.sh](../scripts/ci.sh)、Web 側は [web/scripts/ci.sh](../web/scripts/ci.sh)、動画側は [video/scripts/ci.sh](../video/scripts/ci.sh) を使用する。GitHub Actions の [CI/CD ワークフロー](../.github/workflows/ci-cd.yaml) でも同じスクリプトを実行する。

| 対象 | 検証内容 |
| --- | --- |
| ゲームエンジン・盤面生成 | 再現性、合法手、施設別の得点、個別復旧可能性、終了条件 |
| ソルバー | 共通インタフェース、操作列の合法性、問題の不変性、公式採点 |
| 競技基盤 | ソルバーの読み込み、時間制限、試合失敗、記録、再開、順位計算 |
| プレイヤーインタフェース | 手動プレイ、状態のプレビュー、加点演出、ソルバー再生、履歴 |
| Python・C++ | ビルド、フォーマット、リント、Python の型検査、テスト |
| Web | 静的サイトのビルド、フォーマット、リント、型検査、デプロイ構成 |
| 動画 | Remotion のバンドル、フォーマット、リント、型検査 |

ゲーム側では uv、Ruff、Pyright、pytest、CMake、clang-format、clang-tidy、Make を使用する。Web 側では pnpm、Astro、Biome、TypeScript、Wrangler を使用する。動画側では pnpm、Remotion、Biome、TypeScript を使用する。

ゲーム側・Web 側の検証に成功した後、main ブランチからの所定の実行で Cloudflare Workers にブラウザ版を配信する。

## ドキュメント

| 資料 | 内容 |
| --- | --- |
| [README.md](../README.md) | プロジェクト紹介、環境構築と利用方法 |
| [AGENTS.md](../AGENTS.md) | ゲーム作成者・競技運営者と AI エージェントの開発ガイド |
| [development/](development/) | ゲーム作成者・競技運営者向けのコーディング規約 |
| [requirements.md](requirements.md) | 演習の課題要件 |
| [player/](player/) | 競技参加者向けのルールブック、Python API、コマンド |
| [design/](design/) | ゲーム、競技、盤面生成、ソルバー、GUI、Web、動画の設計 |
| [submission/](submission/) | 提出資料 |
| [handouts/](handouts/) | 教員からの配布資料と確認事項 |
| [archive/](archive/) | 初期の設計案などの過去資料 |
