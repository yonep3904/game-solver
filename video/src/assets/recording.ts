/** 録画素材と編集時刻を Remotion から利用する。 */

import { hasAsset, requireAsset } from "./files";
import { parseRecordingMetadata, type RecordingMetadata } from "./metadata";

export interface RecordingAsset {
  /** Remotion のメディアコンポーネントへ渡す映像の URL。 */
  src: string;

  /** 検証済みの録画メタデータ。 */
  metadata: RecordingMetadata;
}

/** コンポジションの FPS における半開区間 [startFrame, endFrame)。 */
export interface FrameRange {
  startFrame: number;
  endFrame: number;
  durationInFrames: number;
}

/** WebM に対応するメタデータのパスを求める。 */
function metadataPath(videoPath: string): string {
  if (!/\.webm$/i.test(videoPath)) {
    throw new Error("The recording path must have a .webm extension.");
  }

  return videoPath.replace(/\.webm$/i, ".json");
}

/** 映像と対応するメタデータの双方が存在するかを確認する。 */
export function hasRecording(videoPath: string): boolean {
  const jsonPath = metadataPath(videoPath);

  return hasAsset(videoPath) && hasAsset(jsonPath);
}

/** WebM と JSON の存在を確認し、検証済みの録画素材を返す。 */
export async function loadRecording(
  videoPath: string,
): Promise<RecordingAsset> {
  const jsonPath = metadataPath(videoPath);
  const videoSrc = requireAsset(videoPath);
  const jsonSrc = requireAsset(jsonPath);

  const response = await fetch(jsonSrc);
  if (!response.ok) {
    throw new Error(
      `Could not load recording metadata: ${jsonPath} (HTTP ${response.status}).`,
    );
  }

  try {
    const data: unknown = await response.json();
    return { src: videoSrc, metadata: parseRecordingMetadata(data) };
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    throw new Error(`Invalid recording metadata: ${jsonPath}: ${message}`, {
      cause: error,
    });
  }
}

/** ミリ秒をコンポジションの FPS における最も近いフレーム境界に変換する。 */
function toFrame(milliseconds: number, fps: number): number {
  if (!Number.isFinite(fps) || fps <= 0) {
    throw new Error("Composition FPS must be a positive finite number.");
  }

  return Math.round((milliseconds * fps) / 1000);
}

/** 指定シーンを Remotion のトリミング・尺指定に使うフレーム区間へ変換する。 */
export function getSceneFrames(
  metadata: RecordingMetadata,
  name: string,
  fps: number,
): FrameRange {
  const range = metadata.scenes[name];
  if (range === undefined || !Object.hasOwn(metadata.scenes, name)) {
    throw new Error(`Unknown recording scene: ${name}.`);
  }

  const startFrame = toFrame(range.startMs, fps);
  const endFrame = toFrame(range.endMs, fps);
  if (endFrame <= startFrame) {
    throw new Error(`Scene ${name} is shorter than one frame at ${fps} FPS.`);
  }

  return { startFrame, endFrame, durationInFrames: endFrame - startFrame };
}

/** 指定マーカーをコンポジションの FPS における録画のフレーム位置へ変換する。 */
export function getMarkerFrame(
  metadata: RecordingMetadata,
  name: string,
  fps: number,
): number {
  const marker = metadata.markers[name];
  if (marker === undefined || !Object.hasOwn(metadata.markers, name)) {
    throw new Error(`Unknown recording marker: ${name}.`);
  }

  return toFrame(marker, fps);
}
