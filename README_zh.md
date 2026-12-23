# ColorOS 自定义图标资源库

- [中文 (Chinese)](README_zh.md)
- [English](README.md)

本仓库包含 ColorOS 的自定义图标资源

包含经典、暗色、材料（Material）以及莫奈（Monet）动态色彩图标。

[预览地址](https://coloros.github.io/ColorIcons/icons)

## 特性

- 全形态适配：支持经典、莫奈、材料三种视觉风格
- 多维布局：适配ColorOS 16系统多种图标大小，支持 1x1, 1x2, 2x1, 2x2 四种尺寸。
- 自动化构建：内置 Python 脚本，支持自动生成预览页面及资源清单。

## 目录结构

```
├── packages         # 图标包目录（以应用包名命名）
│   └── com.example  # 示例包名
│       ├── monochrome.png   # 位图源文件
│       ├── recfg.svg        # 矢量源文件
│       └── mat_2x2.png      # 支持其他尺寸后缀
├── required         # 必须下载的额外适配文件
├── scripts          # 自动化脚本 (HTML/Manifest/Index 生成)
└── README.md
```

## 贡献指南

适配新应用时，请在 `packages` 目录下新建包名文件夹。仓库不再区分 `global/package`；所有图标都属于包内容。原先那类顶层软件专用适配文件统一放在 `required/`，并作为必须下载资源发布。位图图标直接使用 PNG 维护；只有需要矢量编辑的图标才使用 SVG。同一包内不可同时存在同名 PNG 和 SVG。

文件分组规则如下：

- `monochrome*.svg/png` 归类为 `monet`
- `recbg*.svg/png` 与 `recfg*.svg/png` 归类为 `light`
- `rec_night*.svg/png` 归类为 `dark`
- `mat*.svg/png` 归类为 `mat`
- 其他命名全部视为必须下载文件

并参考以下规范：

1. 尺寸规范

   等比缩放图标本体，使可见内容的最长边达到下表的建议值，再将图标本体放在画布中央。可根据图标的实际视觉效果适当调整本体大小，画布尺寸保持不变。

   | 尺寸 | 画布尺寸（像素） | 图标本体最长边（像素） |
   | --- | --- | --- |
   | 1x1 | 240x240 | 90 |
   | 1x2 | 240x820 | 160 |
   | 2x1 | 820x240 | 160 |
   | 2x2 | 704x704 | 320 |

2. 文件命名规则

- 经典图标：背景 `recbg.png` / 前景 `recfg.png`（支持所有尺寸）
- 暗色模式：仅需前景 `rec_night.png`（支持所有尺寸）
- 莫奈图标：`monochrome.png`（支持所有尺寸）
- 材料图标：`mat.png`（仅支持 1x1）
- 其他尺寸在扩展名前添加 `_1x2`、`_2x1` 或 `_2x2`，例如 `monochrome_2x2.png`。
- SVG 仍可用于真正的矢量图标；位图图标建议直接维护为 PNG。

> 命名示例：如需适配 2x2 的莫奈图标，命名为 `monochrome_2x2.png` 或 `monochrome_2x2.svg`。

## SVG 优化

运行 `python3 scripts/optimize_svg.py` 预览 `packages/` 下的压缩结果；加 `--write` 才会覆盖 SVG，也可传入其他图标目录。只有文件变小且构建使用的 `resvg` 生成的 PNG 完全一致，才采用压缩结果；否则尝试保守压缩，仍不一致则保留原文件。脚本不会改动 PNG 源文件，重复执行也不会再改写已优化的文件。

需要 Python 3、Node.js/npm 和 PATH 上的 `resvg`。首次运行需下载固定版本的 SVGO。CI 在 SVG 转 PNG 前运行优化，不会提交改动。

## 图标对比工具

运行 `python3 scripts/compare_icons.py <来源目录> <目标目录>`。工具按 SHA-256 和解码后的尺寸/RGBA 像素区分文件冲突；像素完全相同但编码不同的图片会保留左右两侧原文件，但从冲突列表和预览中省略。SVG 仍按格式冲突保护，不进行像素比较。`--no-move` 可只读查看。`outline.png` 和 `game_app.png` 会从扫描、搬移及冲突处理中过滤掉。依赖 Pillow（`PIL`）。

## 免责声明

所有应用图标及相关视觉资产均归其各自的原始开发者或版权持有者所有。
本仓库仅提供在ColorOS生态系统内使用的二次改编和格式调整，不声明对任何原始图标设计拥有所有权。
