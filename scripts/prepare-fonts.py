"""公式の DotGothic16 を検証して GUI 用に配置する。"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = ROOT / "src/game_solver/gui/presentation/fonts"
WEB_DIR = ROOT / "web/public/game/fonts"
NAME = "DotGothic16-Regular.ttf"
REVISION = "14517183ab2f75e8bccafc5a0bff6685d268c687"
URL = f"https://raw.githubusercontent.com/fontworks-fonts/DotGothic16/{REVISION}/fonts/ttf/{NAME}"
SHA256 = "155da8f318553c11d9dffc2affbc7c2114c6a46f9740bcf639ed5568af92be71"


def prepare_font(path: Path) -> None:
    """検証済みのローカルファイルを再利用し、必要な場合だけ取得する。"""
    if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == SHA256:
        return

    with urlopen(URL, timeout=30) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise RuntimeError(f"Font checksum mismatch: {URL}")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def main() -> None:
    """Web 配信用にはライセンスと一緒に静的ファイルへコピーする。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", action="store_true", help="Web 配信用にも配置する")
    args = parser.parse_args()
    prepare_font(FONT_DIR / NAME)
    if args.web:
        WEB_DIR.mkdir(parents=True, exist_ok=True)
        for name in (NAME, "OFL.txt"):
            shutil.copyfile(FONT_DIR / name, WEB_DIR / name)
    print(f"Prepared {NAME}")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError) as error:
        sys.exit(f"Failed to prepare font: {error}")
