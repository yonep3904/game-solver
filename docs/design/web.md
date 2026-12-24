# Web 設計

## 目的

本ゲームのブラウザ版を公開し、ゲームに興味を持った人が Python や uv のセットアップを行わずに実際のゲームを体験できるようにする。競技参加者や教員にも、ゲームのルール、操作感、復旧の演出を手軽に確認してもらうことを目的とする。

現在のサイトはゲームを遊ぶためのデモページとして構成している。今後は紹介動画の公開など、ゲームを紹介するサイトとしての機能も検討する。

公式の競技実行環境は Python と uv を使用する st 端末であり、ブラウザ版の実行速度や描画環境は競技結果に影響しない。

## 技術選定

Web プロジェクトは `web/` をルートとし、ゲーム本体の Python プロジェクトと独立した依存関係およびビルド設定を持つ。

| 技術 | 用途 |
| --- | --- |
| Astro 7 | ページの構築と静的サイトの生成 |
| TypeScript | ブラウザからのゲームの読み込み、起動処理、エラー表示 |
| CSS | ページの配色、レイアウト、読み込み表示 |
| ldrs | ローディングアニメーション |
| Pyodide 0.29.4 | WebAssembly を利用したブラウザ上の Python 実行環境 |
| Arcade 4.0.0.dev8 | ネイティブ版と共有する GUI 描画とプレイ画面 |
| Pyglet 3.0.dev11 | ブラウザ向けのウィンドウ、イベント、グラフィックス、音声処理 |
| WebGL | ブラウザ上のゲーム描画 |
| Node.js・pnpm | Web の開発環境、依存関係の管理、ビルド |
| Biome | TypeScript などのフォーマットとリント |
| Cloudflare Workers・Wrangler | 静的アセットの配信とデプロイ |
| GitHub Actions | 自動ビルド、検証、デプロイ |

Astro は、現行のデモページのような静的なページを構築でき、今後紹介動画や複数ページを追加する場合にも対応できるため採用した。ゲームはブラウザ内の Pyodide で Python ソースを実行する。これによりサーバー側にゲームの実行状態を保持せず、ネイティブ版のゲームエンジンと GUI を共有できる。

Arcade と Pyglet の開発版を使用しているのは、ブラウザ上での描画とイベント処理に対応するバージョンに揃えるためである。ネイティブ版も同じバージョンを使用することで、GUI の実装を共通化する。GUI の設計は [ゲーム GUI 設計書](gui.md) を参照する。

## 現在のページ構成

| パス | 内容 |
| --- | --- |
| `/` | ゲームデモ。読み込み状況を表示し、起動完了後にゲーム画面を中央に表示する |
| `/game/game.zip` | ビルド時に生成するゲームの Python ソース |
| `/game/start.py` | ブラウザ用の起動処理 |
| `/game/inspection.py` | 撮影・自動操作向けの状態取得処理 |

起動中はローディングアニメーションと日本語の進捗メッセージを表示する。読み込みに成功した後はローディング表示を隠し、Arcade が生成した canvas にゲームを描画する。起動に失敗した場合はエラー内容をページ上に表示する。

ローディングアニメーションは、OS・ブラウザで動きを減らす設定が有効な場合には非表示とする。

## システム構成

```mermaid
flowchart TD
    SRC[共通 Python ソース] --> BUILD[prepare-game.py]
    BUILD --> ZIP[game.zip]
    ASTRO[Astro ページ・TypeScript・CSS] --> DIST[静的サイト dist]
    ZIP --> DIST
    START[start.py] --> DIST
    DIST --> HOST[Cloudflare Workers 静的アセット]
    HOST --> B[ブラウザ]
    CDN[jsDelivr / PyPI] --> B
    subgraph Browser[ブラウザ内の実行]
        B --> TS[起動用 TypeScript]
        TS --> PY[Pyodide]
        PY --> G[共通ゲームエンジン・Arcade GUI]
        G --> GL[WebGL canvas・音声]
    end
```

### Python ソースの共有

`web/scripts/prepare-game.py` は `src/game_solver/` 内の Python ファイルを `web/public/game/game.zip` にまとめる。Arcade の GUI、ゲームエンジン、競技基盤などの共通ソースを同じコードベースから取得する。

開発サーバーの起動と静的サイトのビルドの前に、このアーカイブを作成する。開発サーバー起動後に Python ソースを変更した場合は、`pnpm prepare:game` でアーカイブを再生成してページを再読み込みする。

現行ブラウザ版の起動処理はゲーム本体の Python 実装を使用している。今後ネイティブ拡張による高速化を行う場合は、ブラウザで共有する処理が Pyodide 上でも実行できることを確認する必要がある。

### ブラウザでの起動処理

[起動スクリプト](../../web/src/scripts/start-game.ts) は以下の順序で処理を行う。

1. jsDelivr の CDN から Pyodide 0.29.4 を動的に読み込む。
2. Pyodide の `micropip` と `pillow` を読み込み、`micropip` で Arcade 4.0.0.dev8 と依存パッケージをインストールする。
3. サイトの配信ベースパスを基準に `game.zip`、`start.py`、`fonts/DotGothic16-Regular.ttf` を `game/` から取得し、FontFace の読み込み完了後に document.fonts に登録する。
4. アーカイブを Pyodide のファイルシステムに展開する。
5. `start.py` を実行し、Arcade のタイトル画面を起動する。
6. ゲームで使用する Tab、Space、矢印キー、Home、End などによるページスクロールやフォーカス移動を防ぐ。
7. ローディング表示を終了する。

Python の実行環境や依存パッケージを外部配信元から取得するため、現行のサイトを遊ぶにはインターネット接続が必要になる。

### ブラウザ向けの互換処理

[ブラウザ用起動ソース](../../web/public/game/start.py) では、共通 GUI をブラウザ上で動作させるための互換処理を適用する。

| 対象 | 内容 |
| --- | --- |
| 整数テクスチャへの書き込み | SpriteList から渡される符号なし整数配列を、WebGL の `i4` テクスチャに対応する符号付き整数のビューへ変換する |
| 音声終了イベント | Pyglet の音声終了コールバックを同期的に登録し、再生状態を更新して終了イベントをキューに追加する |
| タイマー | Pyodide のイベントループで期限を過ぎたタイマーを、次のイベントループで実行するよう補正する |
| 描画間隔 | Arcade の標準起動処理における描画間隔の問題を回避するため、Pyglet のイベントループに明示的に1/60秒の描画間隔を指定する |

互換処理はブラウザ用起動ソースに置き、ゲームのルールやネイティブ版の GUI への影響を抑えている。開発版ライブラリの内部実装に依存するため、Arcade、Pyglet、Pyodide のバージョンを変更した場合には各補正の必要性と動作を再検証する。

### ゲーム状態取得 API

紹介動画の撮影や自動操作では、Canvas に描画された情報を Python 側の実際のゲーム状態から確認できる。
`PUBLIC_GAME_INSPECTION=1` を指定して Astro の開発サーバーを起動するか静的サイトをビルドすると、
ゲーム起動後に `window.gameInspection` が公開される。設定を省略した場合は API が無効となる。

[inspection.py](../../web/public/game/inspection.py) は Arcade の現在の画面を毎回参照し、`ManualPlay`、`PlayProgress`、`GameSession` または `HistoryReview` の情報を JSON に変換する。
TypeScript 側は Pyodide を通じて同期的に呼び出し、通常の JavaScript の値として返す。

| メソッド | 戻り値 |
| --- | --- |
| `getStatus()` | 画面の種類、seed、ターン、得点、操作可能状態など |
| `getProblem()` | 盤面の固定情報。タイトル画面では `null` |
| `getState()` | 確定状態と通電座標。履歴画面では閲覧中の状態、タイトル画面では `null` |
| `getLegalActions()` | 確定状態での合法手。手動プレイ画面以外では空配列 |
| `getHistory()` | プレイ全体で確定した操作列。タイトル画面では空配列 |

`getStatus()` の `screen` は `title`、`playing`、`result`、`history`、`unknown` のいずれかである。
タイトル画面では入力中の `seed` と `error` を返す。
プレイ・リザルト画面では `turn`、`turnLimit`、`score`、`displayScore`、`acceptsInput`、
`animating`（ターン演出中か）、`cursor`、`previewAction`、`rotationChoices`、`canConfirm` を返す。
履歴画面では閲覧中の `turn`、最終ターンの `turnLimit`、閲覧中の `score`、`acceptsInput: false` を返す。
seed は JavaScript の数値精度に依存しないよう文字列で表す。

`getProblem()` は `width`、`height`、`turnLimit`、行優先の二次元配列 `board`、
`batteryPositions`、`emergencyPositions` を返す。
マスは `type` が `powerPlant`、`wire`、`facility`、`battery`、`emergency` のオブジェクト（空白は `null`）であり、
種類に応じて `initialMask`、`points`、`capacity`、`deadline`、`bonus` を保持する。

`getState()` は `turn`、`score`、`wireMasks`、`batteryCharge`、`emergencyEverPowered`、`poweredCells` を返す。
配列の添字は Python API と同じ順序で、座標は `[x, y]` とする。
操作は `type` を持つ JSON オブジェクトで表す。待機は `{"type": "wait"}`、回転は `{"type": "rotate", "x": 3, "y": 5, "orientation": 6}` の形式とする。
`orientation` は回転後の配線の接続マスクであり、`previewAction`、`rotationChoices`、合法手、操作履歴で同じ形式を使用する。

`score` は確定済みの累積得点、`displayScore` は演出中に GUI に表示される得点である。
合法手が存在していてもターン演出中は入力を受け付けないため、
自動操作では `acceptsInput` を確認してから次のキー入力を行う。
状態取得 API はゲームの状態や操作履歴を変更しない。

## ブラウザの互換性と対応方針

### 確認済みの不具合

WebKit 系ブラウザでは以下の不具合を確認しており、現時点では未対応である。

| 環境 | 確認状況 |
| --- | --- |
| iPhone・iPad のブラウザ | Arcade の WebGL コンテキスト作成時に実行時エラーが発生し、ゲームを起動できない |
| iMac の Safari | 起動時のエラーは発生しないが、ゲーム画面の描画が正常に行われない |
| iMac・iPad の WebKit 系以外のブラウザ | 動作未確認 |

iPhone の Safari では、タイトル画面を作成する前の `arcade.Window()` の初期化中に、次のエラーが報告された。

```text
RuntimeError: Tried to create a WebGL context with missing extensions: ['OES_texture_float_linear']
```

例外は Arcade の WebGL バックエンド `WebGLContext.__init__()` で発生している。スタックトレースからは、個々の描画処理において当該拡張を呼び出した時点より前に、コンテキスト作成時に必要な拡張の利用可否を検査していると考えられる。

ゲームが実際にこの拡張を必要としない場合は、検査条件を変更することで起動できる可能性がある。ただし、未対応の拡張に依存する描画処理の有無や、検査を回避した後に正常な描画ができるかは未検証である。

iMac の Safari では例外がなく、描画不具合の原因を特定できていない。iPhone・iPad で発生した拡張不足のエラーと同じ原因であるかも未確認である。

### 今後の対応

現時点の方針として WebKit 系ブラウザはゲームデモの動作対象外とする予定である。ブラウザでゲーム起動処理を行う前に WebKit 系の環境を判定し、該当する場合は Pyodide やゲームの読み込みを開始せず、対応していない旨をページに表示する。

ユーザーには、対応するブラウザでのアクセスや、ネイティブ版の利用方法を案内する。ブラウザの判定はエンジンの違いを考慮し、判定方法と対応ブラウザは実装・動作確認を通じて決定する。

ゲームデモの制限は紹介ページや動画の閲覧には適用しない方針とする。WebKit 系でのゲーム起動と描画の改善については、原因の調査やライブラリの対応状況を踏まえて再検討する。

## 今後のサイト構成

現行サイトはゲームデモがトップページにある。紹介動画を Web でも公開する場合は、ゲームの紹介・動画の閲覧と、実際のプレイをそれぞれ利用しやすいページ構成にする。

以下は検討中の構成例である。最終的なページパスとレイアウトは動画制作後に決定する。

| パス案 | 内容 |
| --- | --- |
| `/` | ゲームの紹介、紹介動画、ゲームデモへの案内 |
| `/play/` | ブラウザ版ゲームデモ |

ページのヘッダーなどには GitHub リポジトリへのリンクを設けることも検討する。参加者がゲームの紹介からソルバーの作成方法やドキュメントへ移動できるようにする。

紹介動画は Remotion を使用して制作する予定である。コードで映像の構成を管理できる性質を活かし、AI エージェントによる制作・調整や再生成を行いやすくする。完成した動画をサイトで公開する場合は、公開形式と配信方法も決定する。現時点で動画の制作・公開機能は未実装である。

## ビルドとデプロイ

Astro のビルド結果は `web/dist/` に出力され、Wrangler が Cloudflare Workers の静的アセットとして配信する。

GitHub Actions では、ゲーム側と Web 側を別々のジョブで検証する。Web 側では依存関係のインストール、静的サイトのビルド、フォーマット、リント、型検査、Wrangler のデプロイ構成の確認を行う。

`main` への push または `main` を選択したワークフローの手動実行で、両方の検証ジョブが成功した場合に Cloudflare Workers へデプロイする。CI では Node.js 24、Python 3.13、pnpm 11.9.0 を使用する。

ローカルでの開発・ビルド・配信確認のコマンドは [Web README](../../web/README.md) を参照する。

## 実装の参照先

| 対象 | 参照先 |
| --- | --- |
| Web の依存関係とスクリプト | [package.json](../../web/package.json) |
| Astro の設定 | [astro.config.mjs](../../web/astro.config.mjs) |
| デモページ | [index.astro](../../web/src/pages/index.astro) |
| ゲーム起動 | [start-game.ts](../../web/src/scripts/start-game.ts) |
| ブラウザ用互換処理 | [start.py](../../web/public/game/start.py) |
| ゲーム状態取得 | [inspection.py](../../web/public/game/inspection.py) |
| 共通ソースのアーカイブ生成 | [prepare-game.py](../../web/scripts/prepare-game.py) |
| Web の検証コマンド | [ci.sh](../../web/scripts/ci.sh) |
| Cloudflare Workers の設定 | [wrangler.jsonc](../../web/wrangler.jsonc) |
| CI/CD | [ci-cd.yaml](../../.github/workflows/ci-cd.yaml) |
