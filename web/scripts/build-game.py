"""Arcade ブラウザー版の静的ファイルを生成する。"""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def main() -> None:
    """公式エンジンと GUI の Python ソースをブラウザー用にまとめる。"""

    root = Path(__file__).resolve().parent.parent.parent  # リポジトリルート
    src = root / "src"
    output = root / "web" / "public" / "game"

    output.mkdir(parents=True, exist_ok=True)
    with ZipFile(output / "game.zip", "w", ZIP_DEFLATED) as archive:
        for path in sorted((src / "game_solver").rglob("*.py")):
            archive.write(path, path.relative_to(src))


if __name__ == "__main__":
    main()
