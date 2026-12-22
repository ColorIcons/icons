import tempfile
import unittest
from pathlib import Path

from compare_icons import copy_directory_conflicts, copy_single_conflict, index_data, move_non_conflicting


class CompareIconsTest(unittest.TestCase):
    def test_moves_new_files_and_keeps_different_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, target = root / "source", root / "target"
            (source / "pkg").mkdir(parents=True)
            (target / "pkg").mkdir(parents=True)
            new = source / "pkg/new.png"
            conflict = source / "pkg/icon.png"
            new.write_bytes(b"new-image")
            conflict.write_bytes(b"new-version")
            (target / "pkg/icon.png").write_bytes(b"old-version")

            result = move_non_conflicting(source, target)

            self.assertEqual(result["moved"], ["pkg/new.png"])
            self.assertEqual(result["conflicts"], ["pkg/icon.png"])
            self.assertFalse(new.exists())
            self.assertEqual(conflict.read_bytes(), b"new-version")
            self.assertEqual((target / "pkg/new.png").read_bytes(), b"new-image")

    def test_removes_identical_source_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, target = root / "source", root / "target"
            source.mkdir()
            target.mkdir()
            (source / "same.png").write_bytes(b"same")
            (target / "same.png").write_bytes(b"same")

            result = move_non_conflicting(source, target)

            self.assertEqual(result["identical"], ["same.png"])
            self.assertFalse((source / "same.png").exists())

    def test_index_groups_conflicts_and_omits_missing_and_identical_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            left, right = root / "left", root / "right"
            left.mkdir()
            right.mkdir()
            (left / "only-left.png").write_bytes(b"left")
            (right / "only-right.png").write_bytes(b"right")
            (left / "same.png").write_bytes(b"same")
            (right / "same.png").write_bytes(b"same")

            for root, version in ((left, b"left"), (right, b"right")):
                (root / "pkg/nested").mkdir(parents=True)
                for name in ("icon.png", "nested/icon.png"):
                    (root / "pkg" / name).write_bytes(version)
            groups = {group["directory"]: group["files"] for group in index_data(left, right)}
            self.assertEqual({name: [row["path"] for row in files] for name, files in groups.items()}, {
                "pkg": ["pkg/icon.png"],
                "pkg/nested": ["pkg/nested/icon.png"],
            })
            self.assertEqual(copy_directory_conflicts(left, right, "pkg", "right"), {"paths": ["pkg/icon.png"], "errors": {}})
            self.assertFalse((left / "pkg/icon.png").exists())
            self.assertEqual((right / "pkg/icon.png").read_bytes(), b"right")
            self.assertEqual((left / "pkg/nested/icon.png").read_bytes(), b"left")
            self.assertFalse((left / "only-right.png").exists())

    def test_outline_png_is_excluded_from_scan_and_adoption(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            left, right = Path(tmp) / "left", Path(tmp) / "right"
            left.mkdir()
            right.mkdir()
            Image.new("RGBA", (1, 1), "red").save(left / "outline.png")
            Image.new("RGBA", (1, 1), "blue").save(right / "outline.png")
            self.assertEqual(index_data(left, right), [])
            self.assertFalse(copy_single_conflict(left, right, "outline.png", "left"))
            result = move_non_conflicting(left, right)
            self.assertEqual(result["moved"], [])
            self.assertTrue((left / "outline.png").exists())
            self.assertTrue((right / "outline.png").exists())

    def test_pixel_identical_pngs_are_kept_and_not_actionable(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            left, right = Path(tmp) / "left", Path(tmp) / "right"
            left.mkdir()
            right.mkdir()
            image = Image.new("RGBA", (3, 2), (40, 80, 120, 255))
            image.save(left / "same.png", compress_level=0)
            image.save(right / "same.png", compress_level=9)
            self.assertNotEqual((left / "same.png").read_bytes(), (right / "same.png").read_bytes())
            self.assertEqual(index_data(left, right), [])
            self.assertFalse(copy_single_conflict(left, right, "same.png", "left"))
            self.assertNotEqual((left / "same.png").read_bytes(), (right / "same.png").read_bytes())
            self.assertTrue((left / "same.png").is_file())
            self.assertTrue((right / "same.png").is_file())
            self.assertEqual(move_non_conflicting(left, right)["conflicts"], ["same.png"])

    def test_single_choice_changes_only_selected_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            left, right = Path(tmp) / "left", Path(tmp) / "right"
            left.mkdir()
            right.mkdir()
            for root, content in ((left, b"left"), (right, b"right")):
                (root / "one.png").write_bytes(content)
                (root / "two.png").write_bytes(content)
            self.assertTrue(copy_single_conflict(left, right, "one.png", "left"))
            self.assertEqual((right / "one.png").read_bytes(), b"left")
            self.assertEqual((right / "two.png").read_bytes(), b"right")
            self.assertTrue(copy_single_conflict(left, right, "two.png", "right"))
            self.assertFalse((left / "two.png").exists())
            self.assertEqual((right / "two.png").read_bytes(), b"right")
            self.assertFalse(copy_single_conflict(left, right, "one.png", "right"))
            with self.assertRaises(ValueError):
                copy_single_conflict(left, right, "../outside.png", "left")

    def test_concurrent_choices_do_not_block_other_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            left, right = Path(tmp) / "left", Path(tmp) / "right"
            left.mkdir()
            right.mkdir()
            for path in (left, right):
                (path / "one.png").write_bytes(b"left-one" if path == left else b"right-one")
                (path / "two.png").write_bytes(b"left-two" if path == left else b"right-two")

            self.assertTrue(copy_single_conflict(left, right, "one.png", "left"))
            self.assertTrue(copy_single_conflict(left, right, "two.png", "right"))
            self.assertEqual((right / "one.png").read_bytes(), b"left-one")
            self.assertFalse((left / "two.png").exists())
            self.assertEqual((right / "two.png").read_bytes(), b"right-two")

    def test_adopting_cleans_empty_source_subdirectories_but_keeps_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            left, right = Path(tmp) / "left", Path(tmp) / "right"
            (left / "pkg").mkdir(parents=True)
            (right / "pkg").mkdir(parents=True)
            (left / "pkg/icon.png").write_bytes(b"left")
            (right / "pkg/icon.png").write_bytes(b"right")
            self.assertTrue(copy_single_conflict(left, right, "pkg/icon.png", "left"))
            self.assertTrue(left.is_dir())
            self.assertFalse((left / "pkg").exists())
            self.assertEqual((right / "pkg/icon.png").read_bytes(), b"left")

    def test_single_choice_respects_svg_sibling(self):
        with tempfile.TemporaryDirectory() as tmp:
            left, right = Path(tmp) / "left", Path(tmp) / "right"
            left.mkdir()
            right.mkdir()
            (left / "icon.png").write_bytes(b"left")
            (right / "icon.png").write_bytes(b"right")
            (right / "icon.svg").write_bytes(b"<svg/>")
            (left / "icon.svg").write_bytes(b"<svg id='left'/>")
            self.assertFalse(copy_single_conflict(left, right, "icon.png", "left"))
            self.assertFalse(copy_single_conflict(left, right, "icon.svg", "left"))
            self.assertEqual((right / "icon.svg").read_bytes(), b"<svg/>")
            self.assertEqual((right / "icon.png").read_bytes(), b"right")

    def test_svg_conflicts_are_visible_but_never_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            left, right = Path(tmp) / "left", Path(tmp) / "right"
            left.mkdir()
            right.mkdir()
            inputs = {left: {"cross.png": b"left png", "paired.png": b"left paired", "both.svg": b"left svg", "ok.png": b"left ok"},
                      right: {"cross.SvG": b"right svg", "paired.png": b"right paired", "paired.svg": b"keep svg", "both.svg": b"right svg", "ok.png": b"right ok"}}
            for root, files in inputs.items():
                for name, data in files.items():
                    (root / name).write_bytes(data)

            self.assertIn("cross.png", move_non_conflicting(left, right)["conflicts"])
            group, = index_data(left, right)
            self.assertEqual(group["directory"], ".")
            rows = {row["path"]: row["protected"] for row in group["files"]}
            self.assertEqual(rows, {"cross.png": True, "paired.png": True, "both.svg": True, "ok.png": False})
            self.assertEqual(copy_directory_conflicts(left, right, ".", "left"), {"paths": ["ok.png"], "errors": {}})
            self.assertEqual(copy_directory_conflicts(left, right, ".", "right"), {"paths": [], "errors": {}})
            self.assertNotIn("ok.png", {p.name for p in left.iterdir()})
            inputs[left].pop("ok.png")
            inputs[right]["ok.png"] = b"left ok"
            for root, files in inputs.items():
                self.assertEqual({p.name: p.read_bytes() for p in root.iterdir()}, files)

    def test_refuses_nested_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            child = root / "child"
            child.mkdir()
            with self.assertRaises(ValueError):
                move_non_conflicting(root, child)


    def test_confirmation_is_inline_and_does_not_reload_list(self):
        from compare_icons import PAGE

        script = PAGE.split("<script>", 1)[1].split("</script>", 1)[0]
        self.assertNotIn("confirm(", script)
        self.assertIn("function requestChoice", script)
        self.assertNotIn("await load()", script)

    def test_previews_render_in_viewport_batches(self):
        from compare_icons import PAGE

        script = PAGE.split("<script>", 1)[1].split("</script>", 1)[0]
        self.assertIn("new IntersectionObserver", script)
        self.assertIn("i += 12", script)
        self.assertIn("image.decoding = 'async'", script)

    def test_pixel_identical_files_are_omitted_from_preview(self):
        from compare_icons import PAGE

        script = PAGE.split("<script>", 1)[1].split("</script>", 1)[0]
        self.assertNotIn("file.pixel_identical", script)


if __name__ == "__main__":
    unittest.main()
