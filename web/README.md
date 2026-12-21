# ブラウザ版 GUI ゲーム

Node.js と pnpm に加え、ゲームの Python ソースをまとめるために `python3` を使います。
以下のコマンドはリポジトリルートから `web/` に移動して実行します。

```sh
cd web
pnpm install
pnpm dev --background
```

Astro が表示した URL をブラウザで開きます。読み込み時に Pyodide を jsDelivr から、Arcade と依存パッケージを PyPI から取得するため、ブラウザ側にインターネット接続が必要です。

`dev` と `build` は `prepare:game` を実行し、共通のゲームエンジンと Arcade GUI の Python ソースを `public/game/game.zip` にまとめます。`public/game/start.py` はブラウザ用の起動ソースで、Astro がそのまま配信します。開発サーバーの起動後に `src/game_solver/` を変更した場合は、`pnpm prepare:game` を実行してからページを再読み込みします。サーバーの停止には `pnpm astro dev stop` を使います。

```sh
bash scripts/ci.sh
```

個別に実行する場合は `setup`、`build`、`format`、`lint`、`typecheck`、`deploy-check` を引数に指定します。GitHub Actions でも同じコマンドを使います。

静的配信の出力先は `web/dist/` です。ブラウザではネイティブ版と同じ Arcade 4.0.0.dev8、Pyglet 3.0.dev11 と Pyodide 0.29.4 を使用します。Python の起動処理で、描画間隔、タイマー、WebGL の整数テクスチャ変換、音声終了イベントを補正しています。依存バージョンを更新する際は、これらの補正を再検証してください。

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

Wrangler は Astro が生成した `web/dist/` を静的アセットとして配信します。公開前に `web/` ディレクトリで次のコマンドを実行して構成を確認できます。

```sh
pnpm build
bash scripts/ci.sh deploy-check
```

GitHub Actions は `main` への push、または `main` を選んだ CI/CD ワークフローの手動実行で、ゲームと Web の CI が成功した後に `game-solver-web` を `workers.dev` にデプロイします。
