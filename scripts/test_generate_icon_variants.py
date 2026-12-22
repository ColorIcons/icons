import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from generate_icon_variants import generate_variants


class GenerateIconVariantsTest(unittest.TestCase):
    def check_variants(self, source: Path):
        original = source.read_bytes()
        for path, suffix, size, width in zip(
            generate_variants(source),
            ("1x2", "2x1", "2x2"),
            ((240, 820), (820, 240), (704, 704)),
            (16, 16, 32),
            strict=True,
        ):
            self.assertEqual(path.name, f"monochrome_{suffix}.png")
            with Image.open(path) as image:
                self.assertEqual(image.size, size)
                x, y = ((dimension - width) // 2 for dimension in size)
                self.assertEqual(image.getbbox(), (x, y, x + width, y + width))
        self.assertEqual(source.read_bytes(), original)

    def test_png_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "monochrome.png"
            base = Image.new("RGBA", (20, 20))
            base.paste((20, 30, 40, 255), (5, 5, 15, 15))
            base.save(source)
            self.check_variants(source)

    @unittest.skipUnless(shutil.which("resvg"), "resvg is not on PATH")
    def test_svg_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "monochrome.svg"
            source.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20">'
                '<rect x="5" y="5" width="10" height="10"/></svg>',
                encoding="utf-8",
            )
            self.check_variants(source)
            self.assertFalse(source.with_suffix(".png").exists())
