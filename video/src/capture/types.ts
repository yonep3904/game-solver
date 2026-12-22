/** Web 版の状態取得 API が返すデータの型。 */

export type Position = readonly [x: number, y: number];

export interface WaitAction {
  type: "wait";
}

export interface RotateAction {
  type: "rotate";
  x: number;
  y: number;
  orientation: number;
}

export type Action = RotateAction | WaitAction;

export type Cell =
  | { type: "powerPlant" }
  | { type: "wire"; initialMask: number }
  | { type: "facility"; points: number }
  | { type: "battery"; points: number; capacity: number }
  | { type: "emergency"; points: number; deadline: number; bonus: number }
  | null;

export interface Problem {
  width: number;
  height: number;
  turnLimit: number;
  board: Cell[][];
  batteryPositions: Position[];
  emergencyPositions: Position[];
}

export interface State {
  turn: number;
  score: number;
  wireMasks: number[];
  batteryCharge: number[];
  emergencyEverPowered: number[];
  poweredCells: Position[];
}

export interface TitleStatus {
  screen: "title";
  seed: string;
  error: string;
}

export interface PlayStatus {
  screen: "playing" | "result";
  seed: string;
  turn: number;
  turnLimit: number;
  score: number;
  displayScore: number;
  acceptsInput: boolean;
  animating: boolean;
  cursor: Position | null;
  previewAction: RotateAction | null;
  rotationChoices: RotateAction[];
  canConfirm: boolean;
}

export interface HistoryStatus {
  screen: "history";
  seed: string;
  turn: number;
  turnLimit: number;
  score: number;
  acceptsInput: false;
}

export interface UnknownStatus {
  screen: "unknown";
}

export type GameStatus =
  TitleStatus | PlayStatus | HistoryStatus | UnknownStatus;

export interface GameInspection {
  getStatus(): GameStatus;
  getProblem(): Problem | null;
  getState(): State | null;
  getLegalActions(): Action[];
  getHistory(): Action[];
}
