/** Pyodide の読み込みとブラウザー版ゲームの起動処理。 */
const pyodideModuleUrl =
  "https://cdn.jsdelivr.net/pyodide/v0.29.4/full/pyodide.mjs";

/** CDN から読み込む Pyodide モジュールのうち、ゲーム起動に使う API。 */
interface PyodideModule {
  loadPyodide(): Promise<{
    loadPackage(packages: string[]): Promise<void>;
    runPythonAsync(code: string): Promise<unknown>;
    runPython(code: string): unknown;
    unpackArchive(buffer: ArrayBuffer, format: "zip"): void;
  }>;
}

/** 撮影や自動操作に使用する読み取り専用の状態取得 API。 */
interface GameInspection {
  getStatus(): unknown;
  getProblem(): unknown;
  getState(): unknown;
  getLegalActions(): unknown;
  getHistory(): unknown;
}

declare global {
  interface Window {
    gameInspection?: GameInspection;
  }
}

/** Python の JSON 文字列を JavaScript の値として取得する。 */
function readInspection(
  runPython: (code: string) => unknown,
  method: string,
): unknown {
  const result = runPython(`game_inspection.${method}()`);
  if (typeof result !== "string") {
    throw new Error("ゲーム状態の取得結果が JSON 文字列ではありません。");
  }
  return JSON.parse(result);
}

/** Web サイトの配信パスを基準にゲームの静的ファイルを取得する。 */
async function fetchGameFile(name: string): Promise<Response> {
  const base = import.meta.env.BASE_URL.replace(/\/$/, "");
  const response = await fetch(`${base}/game/${name}`);
  if (!response.ok) {
    throw new Error(`${name} の取得に失敗しました (HTTP ${response.status})`);
  }
  return response;
}

/** Pyodide にゲームを読み込んで起動し、進捗やエラーをページに表示する。 */
async function startGame(
  startup: HTMLElement,
  status: HTMLElement,
): Promise<void> {
  try {
    // Vite のバンドルには含めず、ブラウザーから CDN のモジュールを読み込む
    const { loadPyodide }: PyodideModule = await import(
      /* @vite-ignore */ pyodideModuleUrl
    );
    const pyodide = await loadPyodide();

    status.textContent = "Arcade を読み込んでいます…";
    // Pyodide 向けの Pillow を読み込んでから、micropip で Arcade 開発版を入れる
    await pyodide.loadPackage(["micropip", "pillow"]);
    await pyodide.runPythonAsync(
      'import micropip\nawait micropip.install("arcade==4.0.0.dev8", pre=True)',
    );

    const [game, start, font] = await Promise.all([
      fetchGameFile("game.zip"),
      fetchGameFile("start.py"),
      fetchGameFile("fonts/DotGothic16-Regular.ttf"),
    ]);
    // Pyglet が初回描画でフォントを選択する前に Canvas へ登録する。
    const face = new FontFace("DotGothic16", await font.arrayBuffer());
    document.fonts.add(await face.load());
    // start.py が game_solver を import できるよう、先に Pyodide のファイルシステムへ展開する
    pyodide.unpackArchive(await game.arrayBuffer(), "zip");
    await pyodide.runPythonAsync(await start.text());
    // ゲーム操作のキーによるフォーカス移動やページスクロールを防ぐ。
    document.querySelector("canvas")?.addEventListener("keydown", (event) => {
      if (
        !event.ctrlKey &&
        !event.altKey &&
        !event.metaKey &&
        !event.shiftKey &&
        [
          "Tab",
          " ",
          "ArrowUp",
          "ArrowDown",
          "ArrowLeft",
          "ArrowRight",
          "Home",
          "End",
        ].includes(event.key)
      ) {
        event.preventDefault();
      }
    });
    if (import.meta.env.PUBLIC_GAME_INSPECTION === "1") {
      const inspection = await fetchGameFile("inspection.py");
      await pyodide.runPythonAsync(await inspection.text());

      /** 指定された状態取得処理を Pyodide 上で実行する。 */
      const read = (method: string): unknown =>
        readInspection((code) => pyodide.runPython(code), method);

      window.gameInspection = {
        getStatus: () => read("get_status"),
        getProblem: () => read("get_problem"),
        getState: () => read("get_state"),
        getLegalActions: () => read("get_legal_actions"),
        getHistory: () => read("get_history"),
      };
    }

    startup.hidden = true;
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    status.textContent = `ゲームを起動できませんでした。\n${message}`;
    console.error(error);
  } finally {
    startup.querySelector("l-cardio")?.remove();
  }
}

const startupElement = document.getElementById("startup");
const statusElement = document.getElementById("status");
if (startupElement && statusElement) {
  void startGame(startupElement, statusElement);
}

export {};
