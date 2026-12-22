/** 動画撮影ライブラリの公開インターフェース。 */

export type { RecordingMetadata, SceneRange } from "@/assets/metadata.ts";
export type {
  CaptureApi,
  CaptureContext,
  CaptureOptions,
  CaptureScenario,
  RecordingContext,
  RecordingScenario,
} from "./capture.ts";
export { Capture } from "./capture.ts";
export type { Direction, Game } from "./game.ts";
export type { Recording } from "./recording.ts";
export type {
  Action,
  Cell,
  GameStatus,
  HistoryStatus,
  PlayStatus,
  Position,
  Problem,
  RotateAction,
  State,
  TitleStatus,
  UnknownStatus,
  WaitAction,
} from "./types.ts";
