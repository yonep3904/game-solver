/** ブラウザ版ゲームの状態取得とキー操作。 */

import type { Page } from "playwright";
import type {
  Action,
  GameInspection,
  GameStatus,
  PlayStatus,
  Position,
  Problem,
  RotateAction,
  State,
  TitleStatus,
} from "./types.ts";

const POLL_INTERVAL_MS = 50;
const INPUT_TIMEOUT_MS = 15_000;

const DIRECTIONS = {
  up: { key: "ArrowUp", dx: 0, dy: -1 },
  down: { key: "ArrowDown", dx: 0, dy: 1 },
  left: { key: "ArrowLeft", dx: -1, dy: 0 },
  right: { key: "ArrowRight", dx: 1, dy: 0 },
} as const;

export type Direction = keyof typeof DIRECTIONS;

/** 撮影シナリオから実行できるゲーム操作と状態取得。 */
export interface Game {
  /** 現在表示中の画面と進行状態を取得する。 */
  getStatus(): Promise<GameStatus>;
  /** 固定の盤面情報を取得する。 */
  getProblem(): Promise<Problem | null>;
  /** 現在の確定状態を取得する。 */
  getState(): Promise<State | null>;
  /** 現在の合法手を取得する。 */
  getLegalActions(): Promise<Action[]>;
  /** 確定済みの操作列を取得する。 */
  getHistory(): Promise<Action[]>;

  /** タイトル画面への遷移を待つ。 */
  waitForTitle(): Promise<void>;
  /** ターン演出が終わり、操作可能になるまで待つ。 */
  waitUntilReady(): Promise<PlayStatus>;
  /** 指定ターンの確定を待つ。 */
  waitUntilTurn(turn: number): Promise<PlayStatus>;
  /** リザルト画面への遷移を待つ。 */
  waitUntilFinished(): Promise<void>;

  /** 指定した seed でゲームを開始する。 */
  start(seed: string): Promise<void>;
  /** 矢印キーで回転対象を移動し、操作結果を確認する。 */
  move(direction: Direction): Promise<void>;
  /** 回転候補を切り替える。 */
  cycleRotation(): Promise<void>;
  /** 回転候補を確定する。 */
  confirmRotation(): Promise<void>;
  /** 待機を一手確定する。 */
  waitTurn(): Promise<void>;
  /** 回転候補を取り消す。 */
  cancelPreview(): Promise<void>;
}

/** 2つのカーソル位置が一致するかを判定する。 */
function samePosition(left: Position | null, right: Position | null): boolean {
  return left === null || right === null
    ? left === right
    : left[0] === right[0] && left[1] === right[1];
}

/** 回転候補が同じ座標・接続マスクを表すかを判定する。 */
function sameRotation(
  left: RotateAction | null,
  right: RotateAction | null,
): boolean {
  return left === null || right === null
    ? left === right
    : left.x === right.x &&
        left.y === right.y &&
        left.orientation === right.orientation;
}

/** ブラウザで実行中のゲームを操作する。 */
export class BrowserGame implements Game {
  private readonly _page: Page;

  /** 起動済みのゲームページを受け取る。 */
  constructor(page: Page) {
    this._page = page;
  }

  /** Web 側で公開される読み取り専用 API を呼び出す。 */
  private async _get<K extends keyof GameInspection>(
    method: K,
  ): Promise<ReturnType<GameInspection[K]>> {
    const result = await this._page.evaluate((name) => {
      const api = (window as Window & { gameInspection?: GameInspection })
        .gameInspection;

      if (!api || typeof api[name] !== "function") {
        throw new Error("The game inspection API is not enabled.");
      }

      return api[name]();
    }, method);

    // メソッドと戻り値の対応は Web 側の状態取得 API の契約に従う
    return result as ReturnType<GameInspection[K]>;
  }

  /** 現在表示中の画面と進行状態を取得する。 */
  getStatus(): Promise<GameStatus> {
    return this._get("getStatus");
  }

  /** 固定の盤面情報を取得する。 */
  getProblem(): Promise<Problem | null> {
    return this._get("getProblem");
  }

  /** 現在の確定状態を取得する。 */
  getState(): Promise<State | null> {
    return this._get("getState");
  }

  /** 現在の合法手を取得する。 */
  getLegalActions(): Promise<Action[]> {
    return this._get("getLegalActions");
  }

  /** 確定済みの操作列を取得する。 */
  getHistory(): Promise<Action[]> {
    return this._get("getHistory");
  }

  /** 状態取得 API を一定間隔で確認し、指定条件の成立を待つ。 */
  private async _waitForStatus<T extends GameStatus>(
    predicate: (status: GameStatus) => status is T,
    description: string,
    timeoutMs: number = INPUT_TIMEOUT_MS,
  ): Promise<T> {
    const deadline = Date.now() + timeoutMs;

    let status = await this.getStatus();
    while (!predicate(status)) {
      if (Date.now() >= deadline) {
        throw new Error(`${description}: ${JSON.stringify(status)}`);
      }
      await this._page.waitForTimeout(POLL_INTERVAL_MS);
      status = await this.getStatus();
    }

    return status;
  }

  /** タイトル画面への遷移を待つ。 */
  async waitForTitle(): Promise<void> {
    await this._waitForStatus(
      (status) => status.screen === "title",
      "Timed out waiting for the title screen",
    );
  }

  /** ターン演出が終わり、操作可能になるまで待つ。 */
  waitUntilReady(): Promise<PlayStatus> {
    return this._waitForStatus(
      (status): status is PlayStatus =>
        status.screen === "playing" && status.acceptsInput,
      "Timed out waiting for the game to accept input",
    );
  }

  /** 指定されたターンの確定を待つ。 */
  waitUntilTurn(turn: number): Promise<PlayStatus> {
    return this._waitForStatus(
      (status): status is PlayStatus =>
        (status.screen === "playing" || status.screen === "result") &&
        status.turn >= turn,
      `Timed out waiting for turn ${turn}`,
    );
  }

  /** 最終ターンの演出が終了し、リザルトを表示するまで待つ。 */
  async waitUntilFinished(): Promise<void> {
    await this._waitForStatus(
      (status): status is PlayStatus => status.screen === "result",
      "Timed out waiting for the result screen",
    );
  }

  /** seed をキー入力してプレイ画面を開始する。 */
  async start(seed: string): Promise<void> {
    if (!/^-?\d{1,22}$/.test(seed) || seed.length > 22) {
      throw new Error("Seed must be an integer of at most 22 characters.");
    }

    // タイトル画面遷移
    const title = await this._waitForStatus(
      (status) => status.screen === "title",
      "The title screen is required to start a game",
    );

    // seed 入力
    await this._page.locator("canvas").click();
    for (const _ of title.seed) {
      await this._page.keyboard.press("Backspace");
    }
    await this._page.keyboard.type(seed);

    await this._waitForStatus(
      (status): status is TitleStatus =>
        status.screen === "title" && status.seed === seed,
      "The seed input was not applied",
    );

    // ゲーム開始
    await this._page.keyboard.press("Enter");
    const started = await this.waitUntilReady();
    if (started.seed !== BigInt(seed).toString()) {
      throw new Error(
        `The game started with a different seed: ${started.seed}`,
      );
    }
  }

  /** 矢印キーで回転対象を移動する。 */
  async move(direction: Direction): Promise<void> {
    const status = await this.waitUntilReady();
    const origin = status.cursor;
    const { key, dx, dy } = DIRECTIONS[direction];
    const legalActions = await this.getLegalActions();

    // 移動先の選択順は GUI 側に任せ、指定方向に候補が存在するかだけを確認する
    const hasDestination = legalActions.some(
      (action) =>
        action.type === "rotate" &&
        (origin === null ||
          (action.x - origin[0]) * dx + (action.y - origin[1]) * dy > 0),
    );

    await this._page.keyboard.press(key);
    await this._waitForStatus((current): current is PlayStatus => {
      if (current.screen !== "playing" || current.turn !== status.turn) {
        return false;
      }
      // 端など、移動先が存在しない場合は現在位置の維持が正常な結果
      if (!hasDestination) {
        return samePosition(current.cursor, origin);
      }
      return (
        current.cursor !== null &&
        (origin === null ||
          (current.cursor[0] - origin[0]) * dx +
            (current.cursor[1] - origin[1]) * dy >
            0)
      );
    }, "The cursor movement was not applied");
  }

  /** Tab キーで選択中の配線の回転候補を切り替える。 */
  async cycleRotation(): Promise<void> {
    const status = await this.waitUntilReady();
    if (status.cursor === null) {
      throw new Error("No wire is selected.");
    }

    const index = status.rotationChoices.findIndex((action) =>
      sameRotation(action, status.previewAction),
    );
    const expected = status.rotationChoices[index + 1] ?? null;

    await this._page.keyboard.press("Tab");
    await this._waitForStatus(
      (current): current is PlayStatus =>
        current.screen === "playing" &&
        sameRotation(current.previewAction, expected),
      "The rotation preview did not change",
    );
  }

  /** Enter キーで回転を確定し、履歴への反映を待つ。 */
  async confirmRotation(): Promise<void> {
    const status = await this.waitUntilReady();
    if (!status.canConfirm || status.previewAction === null) {
      throw new Error("No rotation preview can be confirmed.");
    }

    await this._page.keyboard.press("Enter");
    await this.waitUntilTurn(status.turn + 1);
    const action = (await this.getHistory()).at(-1);
    if (
      action?.type !== "rotate" ||
      !sameRotation(action, status.previewAction)
    ) {
      throw new Error(
        "The confirmed action does not match the selected rotation.",
      );
    }
  }

  /** Space キーで待機を確定する。 */
  async waitTurn(): Promise<void> {
    const status = await this.waitUntilReady();

    await this._page.keyboard.press("Space");
    await this.waitUntilTurn(status.turn + 1);

    if ((await this.getHistory()).at(-1)?.type !== "wait") {
      throw new Error("The wait action was not committed.");
    }
  }

  /** Escape キーでプレビューを取り消す。 */
  async cancelPreview(): Promise<void> {
    await this.waitUntilReady();

    await this._page.keyboard.press("Escape");
    await this._waitForStatus(
      (status): status is PlayStatus =>
        status.screen === "playing" && status.previewAction === null,
      "The rotation preview was not canceled",
    );
  }
}
