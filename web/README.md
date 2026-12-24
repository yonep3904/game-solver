# ブラウザ版 GUI ゲーム

Astro、TypeScript、Pyodide を使用して配線パズルゲームのブラウザ版を提供するプロジェクトです。デスクトップ版と共通の Python ゲームエンジンと Arcade GUI をブラウザ内で実行し、Cloudflare Workers で静的サイトとして配信します。[Web 設計書](../docs/design/web.md) に実装の構成とブラウザの互換性をまとめています。

## 開発環境と実行方法

Node.js 24、pnpm、Python 3 を使用します。Node.js と pnpm が未導入の場合は [Node.js の開発環境](../docs/development/node-setup.md) を参照してください。

リポジトリルートから以下を実行し、依存関係をインストールします。

```sh
pnpm -C web install --frozen-lockfile
```

以下のコマンドは `web/` 内で実行します。

```sh
cd web
pnpm dev --background
```

Astro が表示した URL をブラウザで開きます。読み込み時に Pyodide を jsDelivr から、Arcade と依存パッケージを PyPI から取得するため、ブラウザ側にインターネット接続が必要です。ゲームの準備スクリプトは Python の標準ライブラリを使用します。

開発サーバーはバックグラウンドで起動し、`pnpm astro dev status` で状態を確認できます。終了時には `pnpm astro dev stop` を実行します。

## コマンド

| コマンド                | 内容                                  |
| ----------------------- | ------------------------------------- |
| `pnpm dev --background` | ゲームの開発サーバーを起動            |
| `pnpm prepare:fonts`    | DotGothic16 とライセンスを配置        |
| `pnpm prepare:game`     | 共通の Python ソースを ZIP にまとめる |
| `pnpm build`            | ゲームの準備と静的サイトのビルド      |
| `pnpm preview`          | ビルドした静的サイトをプレビュー      |
| `pnpm deploy`           | Cloudflare Workers に配信             |
| `pnpm deploy:check`     | 配信構成を検証                        |
| `pnpm astro`            | Astro CLI を実行                      |

## ディレクトリ構成

| パス                                                   | 役割                                   |
| ------------------------------------------------------ | -------------------------------------- |
| [src/pages/](src/pages/)                               | Astro のページ                         |
| [src/scripts/](src/scripts/)                           | ブラウザ上のゲーム起動処理             |
| [public/](public/)                                     | 静的アセットとブラウザ用 Python ソース |
| [public/game/start.py](public/game/start.py)           | ゲーム起動とブラウザ互換処理           |
| [public/game/inspection.py](public/game/inspection.py) | ゲーム状態取得 API                     |
| [scripts/prepare-game.py](scripts/prepare-game.py)     | 共通の Python ソースのアーカイブ生成   |
| [scripts/ci.sh](scripts/ci.sh)                         | ビルド・検証用スクリプト               |
| [astro.config.mjs](astro.config.mjs)                   | Astro の設定                           |
| [wrangler.jsonc](wrangler.jsonc)                       | Cloudflare Workers の配信設定          |
| `dist/`                                                | ビルドした静的サイト                   |

生成した `public/game/game.zip` と `dist/` は Git の管理対象外とします。

## ゲームの準備と起動

`dev` と `build` は最初に `prepare:fonts` を実行します。[準備スクリプト](../scripts/prepare-fonts.py) は初回に GitHub から DotGothic16 Regular を取得し、SHA-256 が一致する場合は次回から再利用します。ネイティブ版の TTF と配信用の `public/game/fonts/` は Git 管理外です。ライセンスは TTF と一緒に配信します。

続いて `prepare:game` を実行し、共通のゲームエンジンと Arcade GUI の Python ソースを `public/game/game.zip` にまとめます。`public/game/start.py` はブラウザ用の起動ソースで、Astro がそのまま配信します。開発サーバーの起動後に `src/game_solver/` を変更した場合は、`pnpm prepare:game` を実行してからページを再読み込みします。

ブラウザではデスクトップ版と同じ Arcade 4.0.0.dev8、Pyglet 3.0.dev11 と Pyodide 0.29.4 を使用します。Python の起動処理で、描画間隔、タイマー、WebGL の整数テクスチャ変換、音声終了イベントを補正しています。依存バージョンを更新する際は、これらの補正を再検証してください。

## ゲーム状態取得 API

撮影やブラウザの自動操作で実際のゲーム状態を確認する場合は、開発サーバー起動時に環境変数を指定します。

```sh
PUBLIC_GAME_INSPECTION=1 pnpm dev --background
```

ゲームの起動完了後に `window.gameInspection` から読み取り専用の API を利用できます。
設定を省略した場合は API が公開されません。静的ビルド時にも同じ環境変数を使用できます。

```js
window.gameInspection.getStatus();
window.gameInspection.getProblem();
window.gameInspection.getState();
window.gameInspection.getLegalActions();
window.gameInspection.getHistory();
```

戻り値の詳細と画面ごとの挙動は [Web 設計書](../docs/design/web.md#ゲーム状態取得-api) を参照してください。

## Cloudflare Workers への配信

Wrangler は Astro が生成した `web/dist/` を静的アセットとして配信します。公開前に `web/` 内で次のコマンドを実行して構成を確認できます。

```sh
pnpm build
pnpm deploy:check
```

GitHub Actions は `main` への push、または `main` を選んだ CI/CD ワークフローの手動実行で、ゲームと Web の CI が成功した後に `game-solver-web` を `workers.dev` にデプロイします。

## 検証

リポジトリルートから以下を実行すると、依存関係のインストール、ビルド、フォーマット、リント、型チェック、配信構成の検証をまとめて実行できます。

```sh
bash web/scripts/ci.sh
```

個別に実行する場合は `setup`、`build`、`format`、`lint`、`typecheck`、`deploy-check` を引数に指定します。GitHub Actions の `web` ジョブでも同じコマンドを使用します。

`web/` 内では以下のコマンドも利用できます。

| コマンド                          | 内容                                                    |
| --------------------------------- | ------------------------------------------------------- |
| `pnpm format` / `pnpm format:fix` | フォーマットの確認・修正                                |
| `pnpm lint` / `pnpm lint:fix`     | リント・安全な自動修正                                  |
| `pnpm typecheck`                  | Astro と TypeScript の型チェック                        |
| `pnpm check` / `pnpm check:fix`   | フォーマット・リント・import の整理をまとめて確認・修正 |

検査ルールは [biome.json](biome.json) と [tsconfig.json](tsconfig.json) に定義しています。

## 関連資料

- [Web 設計書](../docs/design/web.md)
- [コーディング規約](../docs/development/coding-conventions.md)
- [Web 開発ガイド](AGENTS.md)
- [Astro 公式ドキュメント](https://docs.astro.build/)
