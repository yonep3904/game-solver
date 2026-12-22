/** ゲーム画面の静止画を保存する。 */

import { resolve } from "node:path";
import type { Page } from "playwright";

export interface Screenshot {
  /** 出力ディレクトリを基準に Canvas を PNG として保存する。 */
  screenshot(path: string): Promise<void>;
}

/** 指定ページの Canvas を撮影するセッション。 */
export class ScreenshotSession implements Screenshot {
  private readonly _page: Page;
  private readonly _outputDir: string;

  /** 撮影対象のページと出力ディレクトリを受け取る。 */
  constructor(page: Page, outputDir: string) {
    this._page = page;
    this._outputDir = outputDir;
  }

  /** 出力ディレクトリを基準に Canvas を画像として保存する。 */
  async screenshot(path: string): Promise<void> {
    await this._page.locator("canvas").screenshot({
      path: resolve(this._outputDir, path),
    });
  }
}
