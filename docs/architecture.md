# アーキテクチャ概要

ゲームと競技基盤、HTTP サーバー、ブラウザ GUI を一つの Git リポジトリで管理する。
競技用の `game/` は単独で配布でき、Web デモは同じゲームエンジンを使う。

## ディレクトリ構成

| ディレクトリ | 役割 | 技術構成 |
| --- | --- | --- |
| `game/` | ゲームルール、得点処理、ソルバー、対戦・手動プレイ用 CLI。競技用の配布単位 | Python 3.13、uv。性能計測に応じて C++ 拡張を検討 |
| `server/` | ゲームの Python API を HTTP/JSON API として提供 | Python 3.13、uv、FastAPI を第一候補とする |
| `web/` | HTTP API を使ったブラウザ向けの操作画面と演出 | React、TypeScript、Vite、pnpm を第一候補とする |
| `docs/` | チーム内向けの課題要件、全体設計、教員配布資料、提出資料 | Markdown |
| `game/docs/` | 参加者に公開する対戦仕様、Python API、利用手順 | Markdown |
| `kit/` | 教員配布の参考実装。独自の競技基盤が揃うまで保管 | Python |

## 依存関係と配布

```text
ブラウザ GUI ── HTTP ──→ server ── Python API ──→ game
                                                  ↑
                                   競技 CLI・参加者ソルバー
```

ゲームルールと状態遷移は `game/` で管理する。
競技 CLI と参加者ソルバーは Python API を直接使い、Web デモは `server/` 経由で利用する。
競技環境には `game/` のみを配布する。参加者向けの入口は [game/README.md](../game/README.md) とする。

`game/` と `server/` はそれぞれ独立した uv プロジェクトとし、開発時に `server/` から `game/` をローカル依存として参照する。
ブラウザ GUI は静的ファイルとしてビルドできる構成を目指す。

課題自体の制約は [課題要件](requirements.md) を参照。
