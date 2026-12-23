# ColorOS Custom Icon Resource Library

- [中文 (Chinese)](README_zh.md)
- [English](README.md)

This repository contains custom icon resources for ColorOS.

It includes classic, dark mode, Material, and Monet dynamic color icons.

[Preview URL](https://coloros.github.io/ColorIcons/icons)

## Features

- Full-style adaptation: Supports three visual styles — Classic, Monet, and Material
- Multi-dimensional layouts: Compatible with multiple icon sizes in ColorOS 16, supporting 1x1, 1x2, 2x1, and 2x2 formats
- Automated build: Built-in Python scripts to automatically generate preview pages and resource manifests

## Directory Structure

```
├── packages # Icon packages (named by application package name)
│ └── com.example # Example package name
│ ├── monochrome.png   # bitmap source
│ ├── recfg.svg        # vector source
│ └── mat_2x2.png      # alternate sizes are supported
├── required # Required extra adaptation files
├── scripts # Automation scripts (HTML/Manifest/Index generation)
└── README.md
```

## Contribution Guidelines

When adapting a new application, create a new folder under `packages`. The repository no longer separates `global/package`; all icons are treated as package content. Software-specific loose adaptation files belong in `required/` and are published as mandatory downloads. Use PNG for bitmap artwork and SVG only for artwork that benefits from vector editing. Do not add both formats with the same filename stem.

File grouping rules:

- `monochrome*.svg/png` is grouped as `monet`
- `recbg*.svg/png` and `recfg*.svg/png` are grouped as `light`
- `rec_night*.svg/png` is grouped as `dark`
- `mat*.svg/png` is grouped as `mat`
- Any other filename is treated as a required file

Then follow the specifications below:

### 1. Size Specifications

Scale the visible artwork proportionally so its longest side matches the recommended length below, then center it on the canvas. Adjust the artwork size if needed for visual balance, but keep the canvas dimensions fixed.

| Size | Canvas (px) | Longest side of artwork (px) |
| ---- | ----------- | ---------------------------- |
| 1x1  | 240x240     | 90                           |
| 1x2  | 240x820     | 160                          |
| 2x1  | 820x240     | 160                          |
| 2x2  | 704x704     | 320                          |

### 2. File Naming Rules

- Classic icons: background `recbg.png` / foreground `recfg.png` (supports all sizes)
- Dark mode: foreground only `rec_night.png` (supports all sizes)
- Monet icons: `monochrome.png` (supports all sizes)
- Material icons: `mat.png` (only supports 1x1)
- Append `_1x2`, `_2x1`, or `_2x2` before the extension for other sizes, for example `monochrome_2x2.png`.
- SVG is supported for vector artwork; PNG is recommended for bitmap artwork.

> Naming example: To adapt a 2x2 Monet icon, name it `monochrome_2x2.png` or `monochrome_2x2.svg`.


## SVG optimization

Run `python3 scripts/optimize_svg.py` to preview savings under `packages/`. Add `--write` to replace SVGs, or pass another icon directory. The script accepts only smaller SVGs that produce exactly the same PNG with `resvg`. If aggressive compression changes the output, it tries conservative compression and otherwise keeps the original. Re-running does not rewrite already optimized files, and source PNGs are not touched.

Requires Python 3, Node.js/npm, and `resvg` on PATH, with a first-run download of the pinned SVGO version. CI runs optimization before rendering SVGs to PNG and does not commit the changes.

## Icon comparison

Run `python3 scripts/compare_icons.py <source-dir> <target-dir>`. It compares SHA-256 and decoded dimensions/RGBA pixels. Byte-different but pixel-identical images keep both originals but are omitted from the conflict list and previews. SVG format conflicts remain protected and are not pixel-compared. Use `--no-move` for read-only review. Files named `outline.png` and `game_app.png` are excluded from scanning, moving, and conflict handling. Pillow (`PIL`) is required.

## Disclaimer

All application icons and related visual assets belong to their respective original developers or copyright holders.  
This repository only provides secondary adaptations and format adjustments for use within the ColorOS ecosystem, and does not claim ownership of any original icon designs.
