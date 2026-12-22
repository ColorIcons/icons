#!/usr/bin/env python3
"""Generate padded monochrome PNG variants from a base icon."""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

VARIANTS = {
    "1x2": ((240, 820), 2),
    "2x1": ((820, 240), 2),
    "2x2": ((704, 704), 4),
}


def load_icon(source: Path) -> Image.Image:
    if source.suffix.lower() == ".svg":
        with TemporaryDirectory() as tmp:
            rendered = Path(tmp) / "icon.png"
            subprocess.run(["resvg", source.resolve(), rendered], check=True)
            with Image.open(rendered) as image:
                return image.convert("RGBA")

    with Image.open(source) as image:
        return image.convert("RGBA")


def generate_variants(source: Path) -> list[Path]:
    base = load_icon(source)
    icon = base.crop(base.getchannel("A").getbbox())
    outputs = []

    for suffix, (size, scale) in VARIANTS.items():
        resized = icon.resize((round(icon.width * scale * 0.8), round(icon.height * scale * 0.8)), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", size, (0, 0, 0, 0))
        canvas.alpha_composite(resized, ((size[0] - resized.width) // 2, (size[1] - resized.height) // 2))
        output = source.with_name(f"{source.stem}_{suffix}.png")
        canvas.save(output)
        outputs.append(output)

    return outputs


def main() -> None:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("packages/com.anthropic.claude/monochrome.png")
    try:
        for output in generate_variants(source):
            print(output)
    except FileNotFoundError as exc:
        if exc.filename == "resvg":
            sys.exit("SVG inputs require resvg on PATH.")
        sys.exit(str(exc))
    except subprocess.CalledProcessError:
        sys.exit(f"resvg could not render {source}")


if __name__ == "__main__":
    main()
