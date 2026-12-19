const pyodideModuleUrl =
  "https://cdn.jsdelivr.net/pyodide/v0.29.4/full/pyodide.mjs";

/** CDN から読み込む Pyodide モジュールのうち、ゲーム起動に使う API。 */
interface PyodideModule {
  loadPyodide(): Promise<{
    loadPackage(packages: string[]): Promise<void>;
    runPythonAsync(code: string): Promise<unknown>;
    unpackArchive(buffer: ArrayBuffer, format: "zip"): void;
  }>;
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

    const [game, start] = await Promise.all([
      fetchGameFile("game.zip"),
      fetchGameFile("start.py"),
    ]);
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
