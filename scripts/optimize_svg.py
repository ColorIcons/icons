"""Minify package SVGs only when their resvg output stays identical."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from xml.etree import ElementTree


SVG = "{http://www.w3.org/2000/svg}svg"
CONFIG = Path(__file__).with_name("svgo.config.mjs").resolve()


def replace_svg(path, data):
    output = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temporary = Path(output.name)
    try:
        with output:
            output.write(data)
        shutil.copymode(path, temporary)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def render_svg(path, data):
    # Use the source directory for relative resources in both versions.
    return subprocess.run(
        ["resvg", "--resources-dir", str(path.parent.resolve()), "-", "-c"],
        input=data, stdout=subprocess.PIPE, check=True,
    ).stdout


def optimize(directory, write=False):
    sources = {}
    for path in sorted(directory.rglob("*.svg")):
        if path.is_symlink() or not path.is_file():
            continue
        data = path.read_bytes()
        try:
            if ElementTree.fromstring(data.decode("utf-8-sig")).tag != SVG:
                raise ValueError("expected an SVG root element")
        except (ValueError, ElementTree.ParseError) as exc:
            raise ValueError(f"{path}: {exc}") from exc
        sources[path] = data

    pending = sources.copy()
    optimized = {}
    baselines = {}
    with tempfile.TemporaryDirectory() as tmp:
        staging = Path(tmp) / "input"
        staging.mkdir()
        profiles = [Path(tmp) / mode for mode in ("0", "1")]
        while pending:
            for i, data in enumerate(pending.values()):
                (staging / f"{i}.svg").write_bytes(data)
            for profile in profiles:
                subprocess.run(
                    ["npm", "exec", "--yes", "--package=svgo@4.0.1", "--", "svgo",
                     "--config", str(CONFIG), "--quiet", "--folder", str(staging),
                     "--output", str(profile)],
                    env={**os.environ, "SVG_OPTIMIZE_SAFE": profile.name}, check=True,
                )
            next_pending = {}
            for i, (path, current) in enumerate(pending.items()):
                filename = f"{i}.svg"
                (staging / filename).unlink()
                candidates = sorted({(profile / filename).read_bytes() for profile in profiles},
                                    key=lambda data: (len(data), data))
                for result in candidates:
                    if len(result) >= len(current):
                        break
                    if path not in baselines:
                        baselines[path] = render_svg(path, sources[path])
                    if render_svg(path, result) == baselines[path]:
                        next_pending[path] = optimized[path] = result
                        break
            # Strictly decreasing byte lengths make the accepted results stable on reruns.
            pending = next_pending

    saved = 0
    for path, result in optimized.items():
        if write:
            replace_svg(path, result)
        print(f"{path}: {len(sources[path])} -> {len(result)} bytes")
        saved += len(sources[path]) - len(result)
    print(f"{'Optimized' if write else 'Would optimize'} {len(optimized)}/{len(sources)} SVGs; {saved} bytes saved.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?",
                        default=Path(__file__).absolute().parents[1] / "packages")
    parser.add_argument("--write", action="store_true", help="replace SVGs that get smaller")
    args = parser.parse_args()
    if not args.directory.is_dir():
        parser.error(f"not a directory: {args.directory}")
    try:
        optimize(args.directory, args.write)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"SVG optimization failed: {exc}\n")


if __name__ == "__main__":
    main()
