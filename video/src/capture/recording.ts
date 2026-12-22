/** 録画中の時刻管理と収録済み映像のメタデータ取得。 */

import { writeFile } from "node:fs/promises";
import { setTimeout } from "node:timers/promises";
import { FilePathSource, Input, WEBM } from "mediabunny";
import type { Page, Video } from "playwright";

import type { RecordingMetadata, SceneRange } from "@/assets/metadata.ts";
import { type Screenshot, ScreenshotSession } from "./screenshot.ts";

/** 撮影シナリオから実行できる録画操作。 */
export interface Recording extends Screenshot {
  /** 現在の録画時刻に名前を付ける。 */
  mark(name: string): void;

  /** 編集用の区間を記録する。 */
  scene(name: string, scenario: () => Promise<void>): Promise<void>;

  /** 指定時間だけ映像を保持する。 */
  pause(milliseconds: number): Promise<void>;
}

/** 録画開始時点の単調増加時計を基準とする録画セッション。 */
export class RecordingSession extends ScreenshotSession implements Recording {
  private readonly _video: Video;
  private readonly _recordingPath: string;
  private readonly _fps: number;
  private readonly _startedAt: number;
  private readonly _markers = new Map<string, number>();
  private readonly _scenes = new Map<string, SceneRange>();

  /** 撮影対象のページ、録画の保存先と計測開始時刻を受け取る。 */
  constructor(
    page: Page,
    outputDir: string,
    recordingPath: string,
    fps: number,
    startedAt: number,
  ) {
    super(page, outputDir);

    const video = page.video();
    if (!video) {
      throw new Error("Browser video recording is not enabled.");
    }

    this._video = video;
    this._recordingPath = recordingPath;
    this._fps = fps;
    this._startedAt = startedAt;
  }

  /** 録画開始からの経過時間をミリ秒で返す。 */
  private _elapsedMs(): number {
    return Math.round(performance.now() - this._startedAt);
  }

  /** 現在の時刻に名前を付ける。 */
  mark(name: string): void {
    if (!name.trim() || this._markers.has(name)) {
      throw new Error(`Invalid or duplicate marker name: ${name}`);
    }

    this._markers.set(name, this._elapsedMs());
  }

  /** 一連の操作の開始時刻と終了時刻を記録する。 */
  async scene(name: string, scenario: () => Promise<void>): Promise<void> {
    if (!name.trim() || this._scenes.has(name)) {
      throw new Error(`Invalid or duplicate scene name: ${name}`);
    }

    const startMs = this._elapsedMs();
    const range = { startMs, endMs: startMs };
    this._scenes.set(name, range);

    try {
      await scenario();
      range.endMs = this._elapsedMs();
    } catch (error) {
      // 中断されたシーンは編集用の区間として保存しない
      this._scenes.delete(name);
      throw error;
    }
  }

  /** 指定時間だけ録画を継続する。 */
  async pause(milliseconds: number): Promise<void> {
    if (!Number.isFinite(milliseconds) || milliseconds < 0) {
      throw new Error(
        "Pause duration must be a finite, non-negative number of milliseconds.",
      );
    }

    await setTimeout(milliseconds);
  }

  /** ブラウザコンテキストの終了後、WebM とメタデータを保存する。 */
  async save(): Promise<void> {
    const metadata = await this._metadata(await this._video.path());

    await this._video.saveAs(this._recordingPath);
    const metadataPath = this._recordingPath.replace(/\.webm$/i, ".json");
    await writeFile(
      metadataPath,
      `${JSON.stringify(metadata, null, 2)}\n`,
      "utf8",
    );
  }

  /** Playwright が生成した一時録画ファイルを破棄する。 */
  async dispose(): Promise<void> {
    await this._video.delete();
  }

  /** 収録済み WebM の実測情報と編集用時刻をまとめる。 */
  private async _metadata(path: string): Promise<RecordingMetadata> {
    const input = new Input({
      source: new FilePathSource(path),
      formats: [WEBM],
    });

    try {
      const track = await input.getPrimaryVideoTrack();
      if (!track) {
        throw new Error("The recording has no video track.");
      }

      const durationMs = Math.round((await input.computeDuration()) * 1000);
      if (!Number.isFinite(durationMs) || durationMs <= 0) {
        throw new Error("Could not determine the recording duration.");
      }

      // 時刻の計測基準には誤差があるので、映像ファイルの長さを上限とする
      return {
        version: 1,
        fps: this._fps,
        width: await track.getDisplayWidth(),
        height: await track.getDisplayHeight(),
        durationMs,
        scenes: Object.fromEntries(
          Array.from(this._scenes, ([name, range]) => [
            name,
            {
              startMs: Math.min(range.startMs, durationMs),
              endMs: Math.min(range.endMs, durationMs),
            },
          ]),
        ),
        markers: Object.fromEntries(
          Array.from(this._markers, ([name, time]) => [
            name,
            Math.min(time, durationMs),
          ]),
        ),
      };
    } finally {
      input.dispose();
    }
  }
}
