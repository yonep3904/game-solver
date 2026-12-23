# Node.js の開発環境

ゲーム側の Python 型チェック（Pyright）、ブラウザ版（`web/`）、紹介動画（`video/`）の開発には Node.js を使用する。学校の st 端末（Ubuntu）など、Node.js が未導入の環境では、ホームディレクトリ内にインストールできる [fnm](https://github.com/Schniz/fnm)（Fast Node Manager）を推奨する。

使用する開発用の Node.js はリポジトリルートの [`.node-version`](../../.node-version) で管理する。現在は Node.js 24（LTS）のメジャーバージョンを指定し、24系の更新を取り込めるようにする。Web・動画の `package.json` の対応バージョン範囲と互換性があり、GitHub Actions もこのファイルを参照する。

既に Node.js 24 を利用できる場合は、インストール作業を省略できる。nvm、mise などのバージョン管理ツールや直接インストールした Node.js も利用できる。

## 1. fnm のインストール

以下は Ubuntu の Bash を想定した手順である。fnm のインストーラには `curl` と `unzip` が必要となる。

```sh
command -v curl
command -v unzip
```

両方のパスが表示されることを確認してから、公式インストーラを実行する。インストール先はホームディレクトリ内で、管理者権限は不要である。必要なコマンドが存在しない場合は端末の管理者に相談する。

```sh
curl -fsSL https://fnm.vercel.app/install | bash -s -- --install-dir "$HOME/.local/share/fnm" --skip-shell
```

`~/.bashrc` の末尾に次の設定を追加する。

```bash
export PATH="$HOME/.local/share/fnm:$PATH"
eval "$(fnm env --shell bash)"
```

Zsh を使用している場合は、同じ PATH 設定と `eval "$(fnm env --shell zsh)"` を `~/.zshrc` に追加する。

ターミナルを開き直すか、Bash なら以下を実行して設定を読み込む。

```sh
source ~/.bashrc
fnm --version
```

## 2. プロジェクトで使用する Node.js のインストール

リポジトリを取得した後、ルートディレクトリ（`.node-version` がある場所）で以下を実行する。fnm は引数を省略するとバージョン指定ファイルを参照する。

```sh
fnm install
fnm use
node --version
npm --version
```

`node --version` が `v24.` で始まることを確認する。以後、新しいターミナルでも同じ Node.js を使用する場合は、現在のバージョンを fnm の既定値に設定できる。

```sh
fnm default "$(node --version)"
```

別の Node.js を使用していた場合や、プロジェクトで指定するバージョンが変更された場合は、リポジトリルートで再度 `fnm install` と `fnm use` を実行する。必要に応じて既定値も更新する。

## 3. Python の型チェック

Python の開発環境（uv、Python 3.13、C++23 のビルドツール等）を用意した上で、リポジトリルートから以下を実行する。

```sh
bash scripts/ci.sh setup
bash scripts/ci.sh build
bash scripts/ci.sh typecheck
```

Node.js をインストールした目的が Pyright による型チェックであれば、ここまででよい。

## 4. pnpm のインストール（Web・動画を開発する場合）

Web・動画プロジェクトも開発する場合は、Node.js を選択した状態で pnpm をインストールする。CI と同じバージョンを使用する。

```sh
npm install --global pnpm@11.9.0
pnpm --version
```

fnm で管理している Node.js では、npm のグローバルパッケージも利用者のホームディレクトリ内にインストールできる。Node.js のバージョンを切り替えた場合、pnpm が利用できなければ再度インストールする。

依存関係のインストールや実行方法については [Web README](../../web/README.md) と [Video README](../../video/README.md) を参照する。

## 参考資料

- [fnm 公式ドキュメント](https://github.com/Schniz/fnm)
- [Node.js のリリース状況](https://nodejs.org/en/about/previous-releases)
- [pnpm のインストール](https://pnpm.io/installation)
- [CI/CD ワークフロー](../../.github/workflows/ci-cd.yaml)
