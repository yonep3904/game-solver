# 紹介動画制作

Remotion、React、TypeScript を使用して配線パズルゲームの紹介動画を制作するプロジェクトです。Playwright でブラウザ版ゲームを操作して撮影素材を生成し、Remotion で素材を編集・レンダリングします。[紹介動画の要件](../docs/design/video.md) に従って MP4 を作成します。

## 開発環境と実行方法

Node.js 24、pnpm、Python 3 を使用します。Node.js と pnpm が未導入の場合は [Node.js の開発環境](../docs/development/node-setup.md) を参照してください。

リポジトリルートから以下を実行し、Web と動画プロジェクトの依存関係、撮影用 Chromium をインストールします。

```sh
pnpm -C web install --frozen-lockfile
pnpm -C video install --frozen-lockfile
pnpm -C video setup:browser
```

以下のコマンドは `video/` 内で実行します。

```sh
cd video
pnpm prepare:assets
pnpm dev
```

撮影時にはブラウザ版ゲームが Pyodide、Arcade と依存パッケージを取得するため、インターネット接続が必要です。動画とゲームの準備スクリプトは Python の標準ライブラリを使用します。

`prepare:assets` は Web 開発サーバーの起動、撮影素材の生成、サーバーの停止を行います。
`dev` は Remotion Studio を起動します。素材を生成済みの場合は `pnpm render` で MP4 を作成できます。

## コマンド

| コマンド              | 内容                                               |
| --------------------- | -------------------------------------------------- |
| `pnpm setup:browser`  | 撮影用 Chromium をインストール                     |
| `pnpm setup:skills`   | AI エージェント用の Remotion skills をインストール |
| `pnpm dev`            | Remotion Studio で編集・プレビュー                 |
| `pnpm prepare:assets` | Web 版ゲームの撮影素材を生成                       |
| `pnpm bundle`         | Remotion のバンドルを生成                          |
| `pnpm render`         | MP4 を `out/introduction.mp4` に生成               |
| `pnpm build`          | 素材生成から MP4 生成までを実行                    |
| `pnpm upgrade`        | Remotion の依存パッケージを更新                    |

## ディレクトリ構成

| パス                                                   | 役割                                                              |
| ------------------------------------------------------ | ----------------------------------------------------------------- |
| [src/](src/)                                           | Remotion のエントリーポイントとコンポジション                     |
| [src/assets/](src/assets/)                             | Remotion からの素材読み込み、メタデータ検証、フレーム区間への変換 |
| [scripts/capture/](scripts/capture/)                   | Playwright によるブラウザ管理、ゲーム操作、静止画撮影、録画       |
| [scripts/capture/main.ts](scripts/capture/main.ts)     | 撮影シナリオ                                                      |
| [scripts/prepare-assets.py](scripts/prepare-assets.py) | Web サーバーの起動・停止と撮影の自動化                            |
| [scripts/ci.sh](scripts/ci.sh)                         | ビルド・検証用スクリプト                                          |
| [biome-plugins/](biome-plugins/)                       | Remotion 固有の静的解析ルール                                     |
| [remotion.config.ts](remotion.config.ts)               | Remotion のビルド・レンダリング設定                               |
| `public/`                                              | 動画素材。自動生成した素材は `public/generated/` に保存           |
| `build/`                                               | Remotion のバンドル                                               |
| `out/`                                                 | レンダリングした動画                                              |

`@/` は `video/src/` を指すインポートエイリアスです。Remotion のバンドルと Node.js 上の撮影スクリプトで利用できます。生成素材、レンダリング結果、バンドルは Git の管理対象外とします。

## 撮影素材の生成

`prepare:assets` は `PUBLIC_GAME_INSPECTION=1` を設定して Web 開発サーバーを起動し、Astro が使用した URL を撮影シナリオに渡します。撮影に失敗した場合も起動したサーバーを停止します。Web 開発サーバーが既に起動している場合はエラーになります。

起動済みの撮影用サーバーを利用する場合は、`video/` 内でシナリオのみを実行できます。

```sh
GAME_URL=http://localhost:4321/ node --import tsx scripts/capture/main.ts
```

撮影シナリオ（`scripts/capture/main.ts`）から撮影ライブラリを `./capture` でインポートします。`Capture` はブラウザ管理を担当し、`ScreenshotSession`・`RecordingSession` が素材を保存します。`outputDir` に保存先を指定し、シナリオ内ではそこからの相対パスを使います。

`capture.run()` ではゲーム操作とスクリーンショット、`capture.record()` ではこれらに加えてシーン・マーカーの記録と映像の保持を行えます。ゲーム操作はキー入力と Web 版の [ゲーム状態取得 API](../docs/design/web.md#ゲーム状態取得-api) を組み合わせ、操作の反映や演出の終了を確認します。seed は文字列で指定します。

```ts
await capture.record(
  "gameplay.webm",
  async ({ game, screenshot, mark, scene, pause }) => {
    await game.start("123");
    await screenshot("initial-board.png");

    await scene("rotation", async () => {
      await game.move("right");
      await game.cycleRotation();
      await pause(1500);
      mark("before-confirm");
      await game.confirmRotation();
      await game.waitUntilReady();
      await pause(1000);
    });
  },
);
```

録画時には WebM と同名の JSON（例: `gameplay.json`）を保存します。メタデータにはバージョン、FPS、解像度、動画の長さ、シーンの開始・終了時刻、マーカーの時刻が含まれます。解像度・長さは Mediabunny で録画ファイルから取得します。シーンとマーカーの名前はそれぞれ重複できません。時刻は録画開始に近い時点を基準に計測するため、実際の録画フレームとは若干の誤差があります。

## Remotion での撮影素材の利用

素材読み込みライブラリは `@/assets` からインポートします。素材のパスには `public/` からの相対パスを指定します。

| API                                   | 用途                                          |
| ------------------------------------- | --------------------------------------------- |
| `hasAsset(path)`                      | 静的素材の存在確認                            |
| `requireAsset(path)`                  | 静的素材の URL の取得                         |
| `hasRecording(videoPath)`             | WebM と対応する JSON の存在確認               |
| `loadRecording(videoPath)`            | WebM の URL と検証済みメタデータの取得        |
| `parseRecordingMetadata(value)`       | JSON データの検証と型付きオブジェクトへの変換 |
| `getSceneFrames(metadata, name, fps)` | シーンのフレーム区間への変換                  |
| `getMarkerFrame(metadata, name, fps)` | マーカーのフレーム位置への変換                |

`loadRecording()` はコンポジションの `calculateMetadata` などで実行し、読み込んだ素材を props として描画コンポジションへ渡します。生成済み素材を実行時に読み込む構成のため、素材生成前もバンドルを作成できます。

```ts
import { getMarkerFrame, getSceneFrames, loadRecording } from "@/assets";

const recording = await loadRecording("generated/gameplay.webm");
const fps = 30;
const clip = getSceneFrames(recording.metadata, "restoration", fps);
const confirmFrame = getMarkerFrame(recording.metadata, "before-confirm", fps);
const confirmFrameInClip = confirmFrame - clip.startFrame;
```

描画時には `OffthreadVideo` の `src` に `recording.src`、`trimBefore` に `clip.startFrame`、`trimAfter` に `clip.endFrame` を渡し、尺を `clip.durationInFrames` に設定してシーンを切り出せます。静止画は `requireAsset("generated/title.png")` の戻り値を Remotion の `Img` に渡して表示できます。

フレーム区間はコンポジションの FPS を使い、最も近いフレーム境界に丸めます。終了フレームは区間に含まれません。したがって連続するシーンの共通境界は同じフレームに変換されます。

## AI エージェント用 skills

`video/` 内で次のコマンドを実行すると、Remotion 公式 skills を Codex と Claude Code 向けにインストールできます。

```sh
pnpm setup:skills
```

インストールした skills と `skills-lock.json` は Git の管理対象外とします。

## 検証

リポジトリルートから以下を実行すると、依存関係のインストール、バンドル、素材生成と MP4 のレンダリング、フォーマット、リント、型チェックをまとめて実行できます。素材生成には前述の Web プロジェクトと Chromium のセットアップが必要です。

```sh
bash video/scripts/ci.sh
```

個別に実行する場合は `setup`、`bundle`、`build`、`format`、`lint`、`typecheck` を引数に指定します。GitHub Actions の `video` ジョブは `setup`、`bundle`、`format`、`lint`、`typecheck` を実行します。

`video/` 内では以下のコマンドも利用できます。

| コマンド                          | 内容                                                    |
| --------------------------------- | ------------------------------------------------------- |
| `pnpm format` / `pnpm format:fix` | フォーマットの確認・修正                                |
| `pnpm lint` / `pnpm lint:fix`     | リント・安全な自動修正                                  |
| `pnpm typecheck`                  | TypeScript の型チェック                                 |
| `pnpm check` / `pnpm check:fix`   | フォーマット・リント・import の整理をまとめて確認・修正 |

検査ルールは [biome.json](biome.json) と [tsconfig.json](tsconfig.json) に定義しています。

Biome の推奨ルールに加え、Remotion 固有の検査を [biome.json](biome.json) と [biome-plugins/](biome-plugins/) に定義しています。検査対象には `Math.random()`、HTML 標準のメディアタグ、不適切な `staticFile()` のパス、CSS transition・URL を指定した背景画像、奇数のコンポジション寸法、`Config` の import 元が含まれます。公式 ESLint ルールとの差分として、動的な素材パス、GIF、`Sequence` の引数、コンポジション名、動画の object-fit、`toneFrequency` のフレーム依存性などは実装時に確認してください。

## 関連資料

- [紹介動画の要件](../docs/design/video.md)
- [コーディング規約](../docs/development/coding-conventions.md)
- [Web README](../web/README.md)
- [Remotion 公式ドキュメント](https://www.remotion.dev/docs/the-fundamentals)
- [描画の再現性（Flickering）](https://www.remotion.dev/docs/flickering)
