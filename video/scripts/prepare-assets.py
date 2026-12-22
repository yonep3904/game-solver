#!/usr/bin/env python3

"""Web 開発サーバーを起動し、紹介動画の素材を生成する。"""

import json
import os
import signal
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent  # リポジトリルート

VIDEO_DIR = ROOT_DIR / "video"
WEB_DIR = ROOT_DIR / "web"


def _read_server() -> tuple[int, str] | None:
    """Astro が記録したバックグラウンドサーバーの PID と URL を返す。"""

    try:
        data = json.loads((WEB_DIR / ".astro" / "dev.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None

    if not isinstance(data, dict):
        raise RuntimeError("Invalid Astro development server information.")

    pid = data.get("pid")
    url = data.get("url")
    if type(pid) is not int or pid <= 0 or not isinstance(url, str):
        raise RuntimeError("Could not read the Astro development server information.")

    return pid, url


def _stop_server(owned_pid: int | None) -> None:
    """起動したサーバーを停止し、別のサーバーには影響を与えない。"""

    server = _read_server()
    if server is not None and (owned_pid is None or server[0] == owned_pid):
        subprocess.run(
            ["pnpm", "exec", "astro", "dev", "stop"],
            cwd=WEB_DIR,
            check=True,
        )
    elif owned_pid is not None:
        # Astro のロックが途中で失われた場合も、起動時に記録した PID を停止する
        with suppress(ProcessLookupError):
            os.kill(owned_pid, signal.SIGTERM)


def _stop_on_signal(signum: int, _frame: object) -> None:
    """SIGTERM でも finally によるサーバー停止を実行する。"""

    raise SystemExit(128 + signum)


def main() -> None:
    """状態取得 API を有効にして撮影し、起動したサーバーを停止する。"""

    status = subprocess.run(
        ["pnpm", "exec", "astro", "dev", "status", "--json"],
        cwd=WEB_DIR,
        check=True,
        capture_output=True,
        text=True,
    )

    if "No dev server is running." not in status.stdout:
        raise RuntimeError(
            "A Web development server is already running. "
            "Stop it before running prepare:assets."
        )

    owned_pid: int | None = None
    may_own_server = True

    try:
        # Astro のバックグラウンドモードはサーバーの準備完了を待って戻る
        startup = subprocess.run(
            ["pnpm", "run", "dev", "--background", "--host", "127.0.0.1"],
            cwd=WEB_DIR,
            env={**os.environ, "PUBLIC_GAME_INSPECTION": "1"},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        print(startup.stdout, end="", flush=True)

        # 状態確認後に別のサーバーが起動した場合も、そのサーバーは停止しない
        if "Dev server already running" in startup.stdout:
            may_own_server = False
            raise RuntimeError("A Web development server is already running.")

        startup.check_returncode()

        server = _read_server()
        if server is None:
            raise RuntimeError("The Astro development server did not start.")

        owned_pid, url = server

        subprocess.run(
            ["node", "--import", "tsx", "scripts/capture/main.ts"],
            cwd=VIDEO_DIR,
            env={**os.environ, "GAME_URL": url},
            check=True,
        )
    finally:
        # 起動・撮影が中断された場合も、自分が起動したサーバーを停止する
        if may_own_server:
            _stop_server(owned_pid)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, _stop_on_signal)
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
    except (RuntimeError, OSError) as error:
        sys.exit(str(error))
    except KeyboardInterrupt:
        sys.exit(130)
