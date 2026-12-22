/** 撮影時のメタデータの形式と JSON の検証。 */

export interface SceneRange {
  startMs: number;
  endMs: number;
}

export interface RecordingMetadata {
  version: 1;
  fps: number;
  width: number;
  height: number;
  durationMs: number;
  scenes: Record<string, SceneRange>;
  markers: Record<string, number>;
}

/** JSON オブジェクトを検証する。 */
function readObject(value: unknown, field: string): Record<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error(`Expected an object at ${field}.`);
  }

  return value as Record<string, unknown>;
}

function readNumber(value: unknown, field: string): number {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new Error(`Expected a finite number at ${field}.`);
  }

  return value;
}

/** 正の数値を検証する。 */
function readPositiveNumber(value: unknown, field: string): number {
  const number = readNumber(value, field);
  if (number <= 0 || !Number.isFinite(number)) {
    throw new Error(`Expected a positive number at ${field}.`);
  }

  return number;
}

/** 正の整数を検証する。 */
function readPositiveInteger(value: unknown, field: string): number {
  const number = readNumber(value, field);
  if (number <= 0 || !Number.isSafeInteger(number)) {
    throw new Error(`Expected a positive integer at ${field}.`);
  }

  return number;
}

/** 録画範囲内の整数のミリ秒値を検証する。 */
function readTime(value: unknown, durationMs: number, field: string): number {
  const number = readNumber(value, field);
  if (!Number.isSafeInteger(number) || !(0 <= number && number <= durationMs)) {
    throw new Error(
      `Expected an integer between 0 and ${durationMs} at ${field}.`,
    );
  }

  return number;
}

/** シーンとマーカーの名前を検証する。 */
function readName(value: string, field: string): string {
  if (!value.trim()) {
    throw new Error(`Expected a non-empty name at ${field}.`);
  }

  return value;
}

/** 録画の JSON データを検証し、バージョン1のメタデータを返す。 */
export function parseRecordingMetadata(value: unknown): RecordingMetadata {
  const data = readObject(value, "metadata");
  if (data.version !== 1) {
    throw new Error(
      "Unsupported recording metadata version. Expected version 1.",
    );
  }

  const fps = readPositiveNumber(data.fps, "fps");
  const width = readPositiveInteger(data.width, "width");
  const height = readPositiveInteger(data.height, "height");
  const durationMs = readPositiveInteger(data.durationMs, "durationMs");

  const scenes = Object.fromEntries(
    Object.entries(readObject(data.scenes, "scenes")).map(([name, value]) => {
      readName(name, "scenes");
      const range = readObject(value, `scenes.${name}`);
      const startMs = readTime(
        range.startMs,
        durationMs,
        `$scenes.${name}.startMs`,
      );
      const endMs = readTime(range.endMs, durationMs, `$scenes.${name}.endMs`);

      if (endMs < startMs) {
        throw new Error(`Scene end precedes its start at scenes.${name}.`);
      }

      return [name, { startMs, endMs }] as const;
    }),
  );

  const markers = Object.fromEntries(
    Object.entries(readObject(data.markers, "markers")).map(
      ([name, value]) =>
        [
          readName(name, "markers"),
          readTime(value, durationMs, `markers.${name}`),
        ] as const,
    ),
  );

  return { version: 1, fps, width, height, durationMs, scenes, markers };
}
