#!/usr/bin/env python3

import sys
from pathlib import Path


def sync_package_icons(packages: Path, output: Path) -> None:
    for svg in packages.rglob("*.svg"):
        png = svg.with_suffix(".png")
        if svg.is_file() and png.is_file():
            raise ValueError(f"both PNG and SVG sources exist: {png} and {svg}")

    for png in output.rglob("*.png"):
        source = packages / png.relative_to(output)
        if png.is_file() and (png.name in {"outline.png", "game_app.png"} or (not source.is_file() and not source.with_suffix(".svg").is_file())):
            png.unlink()


def main() -> None:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    sync_package_icons(root / "packages", root / "out/packages")


if __name__ == "__main__":
    main()
