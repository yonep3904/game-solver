# Remotion video

<p align="center">
  <a href="https://github.com/remotion-dev/logo">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://github.com/remotion-dev/logo/raw/main/animated-logo-banner-dark.apng">
      <img alt="Animated Remotion Logo" src="https://github.com/remotion-dev/logo/raw/main/animated-logo-banner-light.gif">
    </picture>
  </a>
</p>

Welcome to your Remotion project!

## Commands

**Install Dependencies**

```console
npm i --loglevel=error
```

**Start Preview**

```console
npm run dev
```

**Render video**

```console
npx remotion render
```

**Upgrade Remotion**

```console
npx remotion upgrade
```

## Docs

Get started with Remotion by reading the [fundamentals page](https://www.remotion.dev/docs/the-fundamentals).

## Help

We provide help on our [Discord server](https://discord.gg/6VzzNDwUwV).

## Issues

Found an issue with Remotion? [File an issue here](https://github.com/remotion-dev/remotion/issues/new).

## License

Note that for some entities a company license is needed. [Read the terms here](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md).

## AI エージェント用 skills

`video/` 内で以下を実行すると、Remotion 公式 skills を Codex と Claude Code 用にインストールできます。

```bash
pnpm skills:install
```

インストールされた skills と `skills-lock.json` は Git の管理対象外とし、必要に応じてコマンドを実行します。

## 開発時のチェック

リポジトリルートから `bash video/scripts/ci.sh` を実行すると、依存関係のインストール、ビルド、フォーマット、リント、型チェックをまとめて実行できます。

個別のコマンドは `video/` 内で実行します。

| コマンド         | 内容                                                |
| ---------------- | --------------------------------------------------- |
| `pnpm typecheck` | TypeScript の型チェック                             |
| `pnpm lint`      | Biome の静的解析                                    |
| `pnpm format`    | フォーマットの確認                                  |
| `pnpm check`     | Biome の静的解析・フォーマット・import の整理の確認 |
| `pnpm check:fix` | Biome の安全な自動修正                              |

Biome の推奨ルールに加え、Remotion でのレンダリングを考慮した
独自ルールを [biome-plugins/](biome-plugins/) に定義しています。

- フレームごとの再現性を保つために `Math.random()` を避け、`random(seed)` を使用する。
- 素材の読み込みを待つために Remotion のメディアコンポーネントを使用する。
- `staticFile()` に渡す文字列は `public/` からの相対パスとする。
- CSS の transition や URL を指定した backgroundImage を避ける。
- コンポジションの幅・高さは偶数とする。
- `Config` は `@remotion/cli/config` から import する。

独自ルールは主にソースコード上の直接的な記述を検査します。
公式 ESLint ルールのすべてを再現しているわけではありません。
特に動的な素材パス、GIF の扱い、`Sequence` の引数、コンポジション名、
動画の object-fit、`toneFrequency` のフレーム依存性などは実装時に確認してください。
描画の再現性については [Remotion のガイド](https://www.remotion.dev/docs/flickering) も参照してください。
