/** 撮影用 Chromium とブラウザコンテキストの管理。 */

import { dirname, extname, resolve } from "node:path";
import { chromium, type Page } from "playwright";
import { BrowserGame, type Game } from "./game.ts";
import { type Recording, RecordingSession } from "./recording.ts";
import { type Screenshot, ScreenshotSession } from "./screenshot.ts";

const DEFAULT_VIEWPORT = { width: 1100, height: 730 };
const STARTUP_TIMEOUT_MS = 120_000;
const RECORDING_FPS = 30;

/** 撮影時のブラウザ設定。 */
export interface CaptureOptions {
  url: string;
  outputDir: string;
  headless?: boolean;
  viewport?: { width: number; height: number };
}

/** 静止画を撮影するシナリオに渡す操作。 */
export interface CaptureContext extends Screenshot {
  readonly game: Game;
}

/** 録画シナリオに渡すゲーム操作と録画操作。 */
export interface RecordingContext extends CaptureContext, Recording {}

export type CaptureScenario = (context: CaptureContext) => Promise<void>;
export type RecordingScenario = (context: RecordingContext) => Promise<void>;

/** 撮影シナリオの実行インターフェース。 */
export interface CaptureApi {
  /** 新しいゲームページで撮影シナリオを実行する。 */
  run(scenario: CaptureScenario): Promise<void>;
  /** ブラウザの録画と編集用メタデータを保存する。 */
  record(path: string, scenario: RecordingScenario): Promise<void>;
}

/** ゲームを起動し、撮影シナリオを実行する。 */
export class Capture implements CaptureApi {
  private readonly _options: CaptureOptions;

  /** 起動先 URL と撮影環境を設定する。 */
  constructor(options: CaptureOptions) {
    this._options = { ...options, outputDir: resolve(options.outputDir) };
  }

  /** 新しいゲームページで撮影シナリオを実行する。 */
  async run(scenario: CaptureScenario): Promise<void> {
    await this._runScenario(scenario);
  }

  /** ブラウザの録画と編集用メタデータを保存する。 */
  async record(path: string, scenario: RecordingScenario): Promise<void> {
    if (extname(path).toLowerCase() !== ".webm") {
      throw new Error("The recording path must have a .webm extension.");
    }

    await this._runScenario(
      async (context, recording) => {
        if (!recording) {
          throw new Error("Could not start a recording session.");
        }
        await scenario({
          ...context,
          mark: recording.mark.bind(recording),
          scene: recording.scene.bind(recording),
          pause: recording.pause.bind(recording),
        });
      },
      resolve(this._options.outputDir, path),
    );
  }

  /** シナリオごとにブラウザを起動し、終了時に録画を確定する。 */
  private async _runScenario(
    scenario: (
      context: CaptureContext,
      recording?: RecordingSession,
    ) => Promise<void>,
    recordingPath?: string,
  ): Promise<void> {
    const viewport = this._options.viewport ?? DEFAULT_VIEWPORT;
    const browser = await chromium.launch({
      headless: this._options.headless ?? true,
      channel: "chromium",
      args: ["--enable-unsafe-swiftshader"],
    });

    try {
      const context = await browser.newContext({
        viewport,
        deviceScaleFactor: 1,
        ...(recordingPath
          ? {
              recordVideo: {
                dir: dirname(recordingPath),
                size: viewport,
                fps: RECORDING_FPS,
              },
            }
          : {}),
      });

      // 録画はページ生成時から始まるため、その直前の時刻を保存する
      const startedAt = performance.now();
      let session: ScreenshotSession | undefined;
      let completed = false;

      try {
        const page = await context.newPage();
        session = recordingPath
          ? new RecordingSession(
              page,
              this._options.outputDir,
              recordingPath,
              RECORDING_FPS,
              startedAt,
            )
          : new ScreenshotSession(page, this._options.outputDir);

        await this._startGame(page);

        const game = new BrowserGame(page);
        await game.waitForTitle();

        await scenario(
          { game, screenshot: session.screenshot.bind(session) },
          session instanceof RecordingSession ? session : undefined,
        );
        completed = true;
      } finally {
        // コンテキストを閉じると録画が確定する
        await context.close();

        if (session instanceof RecordingSession) {
          try {
            if (completed) {
              await session.save();
            }
          } finally {
            await session.dispose();
          }
        }
      }
    } finally {
      await browser.close();
    }
  }

  /** ゲームページを読み込み、Python と Arcade の起動を待つ。 */
  private async _startGame(page: Page): Promise<void> {
    const response = await page.goto(this._options.url);
    if (!response?.ok()) {
      throw new Error(`Could not open the game page: ${this._options.url}`);
    }

    // 開発サーバーのツールバーがゲームの映像に重ならないようにする
    await page.addStyleTag({
      content: "astro-dev-toolbar { display: none !important; }",
    });

    await page.waitForFunction(
      () =>
        document.getElementById("startup")?.hidden ||
        document
          .getElementById("status")
          ?.textContent?.includes("ゲームを起動できませんでした"),
      undefined,
      { timeout: STARTUP_TIMEOUT_MS },
    );

    if (await page.locator("#startup").isVisible()) {
      throw new Error(
        `Could not start the game: ${await page.locator("#status").innerText()}`,
      );
    }
  }
}
