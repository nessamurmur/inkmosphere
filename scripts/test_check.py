import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check


class Guides(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        change = patch.object(check, "ROOT", self.root)
        change.start()
        self.addCleanup(change.stop)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def passes(self, run):
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                run()
        except SystemExit:
            return False
        return True

    def test_links_need_an_existing_file_and_heading(self):
        self.write(".gitignore", "/vendor/\n*.log\n")
        self.write("vendor/README.md", "[ignored](missing.md)")
        self.write("tool.py", "")
        self.write("INSTALL.md", "# Install\n\n## What changes, and how?\n\n```\n# not a heading\n```\n")
        for link, valid in [
                ("../../INSTALL.md", True), ("../../INSTALL.md#install", True),
                ("../../INSTALL.md#what-changes-and-how", True), ("../../INSTALL.md#not-a-heading", False),
                ("../../INSTALL.md#what-changed", False), ("../../missing.md", False),
                ("../../../outside.md", False), ("#new-guide", True), ("#old-guide", False),
                ("../../tool.py#L3", True), ("https://example.com/#install", True)]:
            with self.subTest(link=link):
                self.write("a/new folder/README.md", f"# New guide\n\n[link]({link})\n")
                self.assertEqual(self.passes(check.check_links), valid)

    def test_text_that_a_build_script_cuts_on_stays_in_both_files(self):
        files = {name: (ROOT / name).read_text(encoding="utf-8") for name in (
            "scripts/package-linux.sh", "NATIVE.md", "PLATFORMS.md", "START-HERE.md",
            "portable/assets.py", "portable/web/runtime.js")}
        for name, text in files.items():
            self.write(name, text)
        self.assertTrue(self.passes(check.check_cuts))
        for name, old, new in [
                ("NATIVE.md", "## Build from source", "## Build from source on Linux"),
                ("PLATFORMS.md", "## Paper and voice", "### Paper and voice"),
                ("START-HERE.md", "(NATIVE.md)", "(README.md)"),
                ("portable/web/runtime.js", "opencode/abi.mjs", "abi.mjs"),
                ("scripts/package-linux.sh", "## Build from source", "## Build the app"),
                ("scripts/package-linux.sh", "## Paper and voice", "## Voice"),
                ("scripts/package-linux.sh", "(NATIVE.md)", "(LINUX.md)"),
                ("portable/assets.py", "opencode/abi.mjs", "abi.mjs")]:
            with self.subTest(name=name, new=new):
                self.write(name, files[name].replace(old, new))
                self.assertFalse(self.passes(check.check_cuts))
                self.write(name, files[name])


if __name__ == "__main__":
    unittest.main()
