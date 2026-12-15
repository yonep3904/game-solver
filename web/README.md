# Grid Restore ブラウザー版

Node.js と pnpm に加え、ゲームの Python ソースをまとめるために `python3` を使います。リポジトリルートから実行します。

```sh
pnpm -C web install
pnpm -C web dev --background
```

Astro が表示した URL をブラウザで開きます。読み込み時に Pyodide を jsDelivr から、Arcade と依存パッケージを PyPI から取得するため、ブラウザー側にインターネット接続が必要です。

`dev` と `build` は `prepare:game` を実行し、共通のゲームエンジンと Arcade GUI の Python ソースを `public/game/game.zip` にまとめます。`public/game/start.py` はブラウザー用の起動ソースで、Astro がそのまま配信します。開発サーバーの起動後に `src/game_solver/` を変更した場合は、`pnpm -C web prepare:game` を実行してからページを再読み込みします。サーバーの停止には `pnpm -C web astro dev stop` を使います。

```sh
bash web/scripts/ci.sh
```

個別に実行する場合は `setup`、`build`、`format`、`lint`、`typecheck`、`deploy-check` を引数に指定します。GitHub Actions でも同じコマンドを使います。

静的配信の出力先は `web/dist/` です。ブラウザーでは Arcade 4.0.0.dev8 と Pyodide 0.29.4 を使用します。Python の起動処理で、描画間隔、タイマー、WebGL の整数テクスチャ変換を補正しています。依存バージョンを更新する際は、これらの補正を再検証してください。

## Cloudflare Workers への配信

Wrangler は Astro が生成した `web/dist/` を静的アセットとして配信します。公開前にリポジトリルートから次のコマンドで構成を確認できます。

```sh
pnpm -C web build
bash web/scripts/ci.sh deploy-check
```

GitHub Actions は `main` への push、または `main` を選んだ CI/CD ワークフローの手動実行で、ゲームと Web の CI が成功した後に `game-solver-web` を `workers.dev` にデプロイします。初回の実行前に以下を設定します。

1. Cloudflare で `workers.dev` のアカウント用サブドメインを設定します。
2. Cloudflare で対象アカウントに限定したデプロイ用 API トークンを作成します。[Cloudflare の GitHub Actions ガイド](https://developers.cloudflare.com/workers/ci-cd/external-cicd/github-actions/)
3. GitHub の **Settings → Environments** で `production` を作成し、環境変数 `CLOUDFLARE_ACCOUNT_ID`（Variables）と環境シークレット `CLOUDFLARE_API_TOKEN`（Secrets）を登録します。
