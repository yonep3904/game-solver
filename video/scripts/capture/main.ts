/** 紹介動画用の素材を生成する撮影シナリオ。 */

import { resolve } from "node:path";
import { Capture } from "./capture";

const capture = new Capture({
  url: process.env.GAME_URL ?? "http://localhost:4321/",
  outputDir: resolve(import.meta.dirname, "../../public/generated"),
  viewport: { width: 1100, height: 730 },
});

const seed = "123";

// 静止画の撮影
await capture.run(async ({ game, screenshot }) => {
  await screenshot("title.png");

  await game.start(seed);
  await screenshot("initial-board.png");
});

// プレイ映像の録画
await capture.record(
  "gameplay.webm",
  async ({ game, screenshot, mark, scene, pause }) => {
    await game.start(seed);

    await scene("initial-board", async () => {
      await pause(2000);
    });

    await scene("rotation", async () => {
      await game.move("right");
      await pause(500);

      await game.cycleRotation();
      await pause(1500);
    });

    await scene("restoration", async () => {
      await pause(500);

      mark("before-confirm");
      await game.confirmRotation();
      mark("after-confirm");

      await game.waitUntilReady();
      mark("restoration-complete");

      await pause(2000);

      await screenshot("restoration.png");
    });
  },
);
