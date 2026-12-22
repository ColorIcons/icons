import tempfile
import unittest
from pathlib import Path

from sync_package_icons import sync_package_icons


class IconSourceRulesTest(unittest.TestCase):
    def make_tree(self, root: Path) -> tuple[Path, Path]:
        packages = root / "packages"
        output = root / "out/packages"
        (packages / "com.example").mkdir(parents=True)
        (output / "com.example").mkdir(parents=True)
        return packages, output

    def test_outline_png_is_removed_from_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            packages, output = self.make_tree(Path(tmp))
            outline = output / "com.example/outline.png"
            outline.touch()
            sync_package_icons(packages, output)
            self.assertFalse(outline.exists())

    def test_deleted_source_removes_stale_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            packages, output = self.make_tree(Path(tmp))
            (output / "com.example/monochrome.png").touch()
            sync_package_icons(packages, output)
            self.assertFalse((output / "com.example/monochrome.png").exists())

    def test_deleted_source_keeps_output_when_sibling_format_remains(self):
        with tempfile.TemporaryDirectory() as tmp:
            packages, output = self.make_tree(Path(tmp))
            (packages / "com.example/monochrome.svg").touch()
            (output / "com.example/monochrome.png").touch()
            sync_package_icons(packages, output)
            self.assertTrue((output / "com.example/monochrome.png").exists())

    def test_nested_icons_are_checked_and_stale_output_is_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            packages, output = self.make_tree(Path(tmp))
            source_dir = packages / "com.example/nested"
            source_dir.mkdir()
            (source_dir / "icon.svg").touch()
            (source_dir / "icon.png").touch()
            with self.assertRaisesRegex(ValueError, "both PNG and SVG"):
                sync_package_icons(packages, output)

            (source_dir / "icon.svg").unlink()
            (source_dir / "icon.png").unlink()
            stale = output / "com.example/nested/icon.png"
            stale.parent.mkdir(parents=True)
            stale.touch()
            sync_package_icons(packages, output)
            self.assertFalse(stale.exists())

    def test_conflicting_sources_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            packages, output = self.make_tree(Path(tmp))
            (packages / "com.example/monochrome.png").touch()
            (packages / "com.example/monochrome.svg").touch()
            with self.assertRaisesRegex(ValueError, "both PNG and SVG"):
                sync_package_icons(packages, output)


if __name__ == "__main__":
    unittest.main()
