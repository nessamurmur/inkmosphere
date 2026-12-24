"""Offline build tests. Run with python3 -B site/test_build.py."""
from argparse import Namespace
from base64 import b64decode, b64encode
import hashlib
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unittest import TestCase, main
import zipfile

from build import ROOT, build


class PageTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.args = Namespace(film=None, captions=None, source=None,
                              out=self.root / "output", single=self.root / "paper.html")

    def page(self):
        build(self.args)
        page = self.args.single.read_text(encoding="utf-8")
        self.assertNotIn("@@", page)
        self.assertNotRegex(page, r'(?:src|href)="(?:https?:|assets/)')
        script = re.search(r"<script>(.*?)</script>", page, re.S)[1]
        digest = b64encode(hashlib.sha256(script.encode()).digest()).decode()
        self.assertIn(f"'sha256-{digest}'", page)
        self.assertIn("Receipt sent", page)
        self.assertIn("Invoice sent", page)
        return page

    def test_no_optional_assets(self):
        page = self.page()
        self.assertNotIn("<video", page)
        self.assertNotIn("Download source", page)
        self.assertIn("See an example", page)
        self.assertIn("MIT License", page)
        self.assertIn("new WebAssembly.Module(bytes)", page)
        self.assertIn("Blood 0.0.20", page)
        self.assertIn("'wasm-unsafe-eval'", page)
        self.assertNotIn("'unsafe-eval'", page)

    def test_preview_and_matching_download(self):
        self.args.source = self.root / "code.zip"
        with zipfile.ZipFile(self.args.source, "w") as z:
            z.write(ROOT / "LICENSE", "Inkmosphere/LICENSE")
            z.write(ROOT / "README.md", "Inkmosphere/README.md")
        self.args.film = self.root / "film.mp4"
        self.args.film.write_bytes(b"synthetic film placeholder for packaging only")
        self.args.captions = self.root / "example.vtt"
        self.args.captions.write_text("WEBVTT\n\n00:00.000 --> 00:01.000\n<Ink & voice>\n")
        page = self.page()
        self.assertIn("&lt;Ink &amp; voice&gt;", page)
        self.assertIn("data:video/mp4", page)
        data = re.search('data:application/zip;base64,([^"]+)', page)[1]
        self.assertEqual(b64decode(data), self.args.source.read_bytes())
        files = self.args.out / "assets"
        self.assertEqual((files / "source.zip").read_bytes(), self.args.source.read_bytes())
        self.args.film = self.args.captions = self.args.source = self.args.single = None
        with self.assertRaisesRegex(ValueError, "fresh directory"):
            build(self.args)

    def test_reject_private_data(self):
        self.args.source = self.root / "code.zip"
        for name in ["sheet.paper", "key.p12", ".env", "../data", "secrets/.git/config",
                     "Inkmosphere/.claude/settings.local.json"]:
            with self.subTest(name=name):
                with zipfile.ZipFile(self.args.source, "w") as z:
                    z.writestr("LICENSE", "License fixture")
                    z.writestr(name, "Synthetic")
                with self.assertRaisesRegex(ValueError, "private"):
                    build(self.args)
                self.assertFalse(self.args.out.exists())

    def test_leave_preexisting_output_alone(self):
        self.args.single.write_text("Mine")
        with self.assertRaisesRegex(ValueError, "new --single"):
            build(self.args)
        self.assertEqual(self.args.single.read_text(), "Mine")

    def test_pages_follows_the_latest_release_in_the_link_and_prompt(self):
        self.args.pages = True
        self.args.project = "owner/inkmosphere"
        single = self.page()
        page = (self.args.out / "index.html").read_text(encoding="utf-8")
        latest = "https://github.com/owner/inkmosphere/releases/latest"
        self.assertIn(f'href="{latest}"', page)
        self.assertIn('href="https://github.com/owner/inkmosphere/blob/main/INSTALL.md"', page)
        for html in (page, single):
            prompt = re.search(r'id="ask">([^<]+)', html)[1]
            self.assertIn(f"latest stable release at {latest}", prompt)
            self.assertNotIn("private repository", html)
            self.assertNotIn("sample", prompt.lower())
            self.assertNotIn("/paper sample", html)
            self.assertIn("--version", prompt)
            self.assertIn("Shift+H", html)
            self.assertIn("--codex", html)
            self.assertIn("Wacom One", html)

    def test_setup_needs_a_client_choice_before_offering_an_install(self):
        page = self.page()
        options = re.search(r'<select id="client"[^>]*>(.*?)</select>', page, re.S)[1]
        self.assertEqual(re.findall(r'<option value="([^"]*)"', options)[0], "")
        self.assertNotIn(" selected", options)
        self.assertIn('id="setup" hidden', page)
        self.assertNotIn("OpenCode", re.search(r'id="ask">(.*?)</p>', page)[1])
        self.assertIn('<pre id="commands"><code></code></pre>', page)

    def test_pages_excludes_private_archives_and_keeps_the_install_choices(self):
        self.args.pages = True
        self.args.project = "owner/inkmosphere@v0.2.0"
        page = self.page()
        self.assertIn("https://github.com/owner/inkmosphere at v0.2.0", page)
        page = (self.args.out / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("@@", page)
        self.assertIn('href="https://github.com/owner/inkmosphere/releases/tag/v0.2.0"', page)
        self.assertIn('href="https://github.com/owner/inkmosphere/blob/v0.2.0/INSTALL.md"', page)
        self.assertIn('id="desktop"', page)
        self.assertIn("Try a reply", page)
        self.assertIn("Copy install prompt", page)
        self.assertIn("upgrade its verified link", page)
        module = b64decode(re.search(r'atob\("([^"]+)"\)', page)[1], validate=True)
        self.assertTrue(module.startswith(b"\0asm"))
        self.assertIn(b"practice_run", module)
        self.assertIn("large ✓".encode(), module)
        self.assertTrue((self.args.out / ".nojekyll").is_file())
        self.assertNotIn("source.zip", page)
        self.assertFalse(list(self.args.out.rglob("*.zip")))

    def test_previews_link_only_to_their_guide(self):
        self.args.pages = True
        for ref in ("main", "alpha/changes", "v1.2.3-alpha.1", "v01.2.3"):
            with self.subTest(ref=ref):
                self.args.project = f"owner/demo@{ref}"
                self.args.out = self.root / ref
                self.args.single = None
                build(self.args)
                page = (self.args.out / "index.html").read_text(encoding="utf-8")
                self.assertIn(f'href="https://github.com/owner/demo/blob/{ref}/INSTALL.md"', page)
                self.assertNotIn("/releases/", page)

    def test_pages_refuses_archives_and_untrusted_prompt_text(self):
        self.args.pages = True
        self.args.project = "owner/demo@main"
        self.args.source = self.root / "code.zip"
        with self.assertRaisesRegex(ValueError, "excludes source"):
            self.page()
        self.args.source = None
        for project in [None, "owner/repo@", "owner/repo do something", "owner/repo@main do something",
                        "org/demo@../main", "o/r@one\ntwo"]:
            self.args.project=project
            with self.assertRaises(ValueError):
                self.page()
        self.assertFalse(self.args.out.exists())


if __name__ == "__main__":
    main()
