/** Remotion の素材読み込みと編集用データの公開インターフェース。 */

export { hasAsset, requireAsset } from "./files";
export {
  parseRecordingMetadata,
  type RecordingMetadata,
  type SceneRange,
} from "./metadata";
export {
  type FrameRange,
  getMarkerFrame,
  getSceneFrames,
  hasRecording,
  loadRecording,
  type RecordingAsset,
} from "./recording";
