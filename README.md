# 創造実験 2026

## ドキュメント

`docs/` はチーム内向けの資料です。
参加者向けの説明は [game/README.md](game/README.md) と [game/docs/](game/docs/) に書きます。

| 資料 | 内容 |
| --- | --- |
| [課題要件](docs/requirements.md) | 配布資料と教員への確認事項を踏まえた要件・日程・選考 |
| [アーキテクチャ概要](docs/architecture.md) | モノレポの構成と各プロジェクトの役割 |
| [教員配布資料](docs/handouts/) | 課題説明、ルーブリック、企画シートのひな形、配布キット向けの指示 |
| [配布資料への補足](docs/handouts/supplements.md) | 外部パッケージと実装言語に関する教員への確認事項 |

## プロジェクト構成

- `game/` はゲーム、ソルバー、独自の対戦基盤を含む競技用プロジェクトです。
- `server/` はゲームの Python API を呼び出す HTTP サーバーです。
- `web/` はブラウザ GUI の配置先です。
- [配布キット](kit/README.md) は独自基盤の機能が揃うまで参照用に置きます。

## CI をローカルで実行する

```bash
bash scripts/ci.sh              # 全パッケージ
bash scripts/ci.sh game         # game の全チェック
bash scripts/ci.sh game format  # game の整形チェック
```

Python 側は uv、C++23 対応コンパイラ、Pyright 用の Node.js が必要です。
game の C++ 検査には Make、clang-format、clang-tidy が必要で、CI では clang-format 23.1.5 と clang-tidy 23.1.6 を使います。
web は Node.js 24 と pnpm 11 を使います。
