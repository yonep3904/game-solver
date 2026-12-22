#!/usr/bin/env python3

"""Arcade ブラウザー版の静的ファイルを生成する。"""

import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT_DIR = Path(__file__).resolve().parent.parent.parent  # リポジトリルート

SRC_DIR = ROOT_DIR / "src"
WEB_DIR = ROOT_DIR / "web"


def main() -> None:
    """公式エンジンと GUI の Python ソースをブラウザー用にまとめる。"""

    source = SRC_DIR / "game_solver"
    destination = WEB_DIR / "public" / "game" / "game.zip"

    if not source.is_dir():
        raise RuntimeError(f"Source directory does not exist: {source}")

    paths = sorted(source.rglob("*.py"))
    if not paths:
        raise RuntimeError(f"No Python source files found: {source}")

    destination.parent.mkdir(parents=True, exist_ok=True)

    temporary = destination.with_suffix(".zip.tmp")

    try:
        with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
            for path in paths:
                archive.write(path, path.relative_to(SRC_DIR))

        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)

    print(f"Generated {destination} ({len(paths)} files).", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError) as error:
        sys.exit(str(error))
    except KeyboardInterrupt:
        sys.exit(130)
