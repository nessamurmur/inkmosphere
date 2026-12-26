from argparse import Namespace
from base64 import b64decode, b64encode
import hashlib
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch
import zipfile

from build import ROOT, build, duration, transcript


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
        self.assertNotRegex(page, r"(?m)^[ \t]+$")
        self.assertNotRegex(page, r'(?:src|href)="(?:https?:|assets/)')
        script = re.search(r"<script>(.*?)</script>", page, re.S)[1]
        self.assertEqual(re.findall(r"(?m)^(?:import|export)\b.*", script), [])
        digest = b64encode(hashlib.sha256(script.encode()).digest()).decode()
        self.assertIn(f"'sha256-{digest}'", page)
        self.assertIn("Receipt processed", page)
        self.assertIn("Invoice processed", page)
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
        with patch("build.duration", return_value=91.0) as probe:
            page = self.page()
        probe.assert_called_once_with(self.args.film)
        self.assertIn('class="duration">1:31</span>', page)
        self.assertEqual(page.count("data:video/mp4"), 1)
        self.assertNotIn("Codex supplied the circle", page)
        self.assertIn('id="film-title">Inkmosphere demo', page)
        self.assertIn("&lt;Ink &amp; voice&gt;", page)
        self.assertNotIn('type="video/webm"', page)
        self.assertIn("data:video/mp4", page)
        data = re.search('data:application/zip;base64,([^"]+)', page)[1]
        self.assertEqual(b64decode(data), self.args.source.read_bytes())
        files = self.args.out / "assets"
        self.assertEqual((files / "source.zip").read_bytes(), self.args.source.read_bytes())
        self.args.film = self.args.captions = self.args.source = self.args.single = None
        with self.assertRaisesRegex(ValueError, "fresh directory"):
            build(self.args)

    def test_pages_references_and_garden(self):
        self.args.pages = True
        self.args.project = "owner/project"
        local = self.page()
        self.assertNotIn("og:image", local)
        self.assertNotIn("data-doc", local)
        html = (self.args.out / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="https://blood-lang.org/"', html)
        self.assertIn("Now written in Blood", html)
        self.assertIn("https://owner.github.io/project/assets/share.png", html)
        self.assertNotIn("data-doc", html)
        docs = re.findall(r'href="https://github.com/owner/project/blob/main/([^"]+)"', html)
        self.assertTrue({"INSTALL.md", "PRIVACY.md", "PLATFORMS.md", "CONNECT.md"} <= set(docs))
        for doc in docs:
            self.assertTrue((ROOT / doc).is_file(), doc)
        for src in re.findall(r'"(assets/[^"]+)"', html):
            asset, version = src.split("?v=")
            path = self.args.out / asset
            self.assertTrue(path.is_file(), asset)
            self.assertEqual(version, hashlib.sha256(path.read_bytes()).hexdigest()[:12])
        for copy in (html, local):
            for phrase in ("Emulation only", "Test devices only", "Uninstalling deletes local papers",
                           "Source only", "Configuration checks only", "Scripted reply"):
                self.assertIn(phrase, copy)
            for name in ("inter", "inter-tight", "plex-mono"):
                self.assertTrue((self.args.out / "assets" / f"{name}.woff2").is_file())
        for sheet in ("rose.png", "rosemary.png", "share.png"):
            self.assertTrue((self.args.out / "assets" / sheet).is_file())

    def test_garden_film_assets_and_public_credits(self):
        self.args.pages = True
        self.args.project = "owner/project"
        self.args.film = self.root / "reviewed.mp4"
        self.args.film.write_bytes(b"reviewed take")
        self.args.webm = self.root / "reviewed.webm"
        self.args.webm.write_bytes(b"matching VP9")
        self.args.captions = ROOT / "site/film/rosemary.vtt"
        digest = hashlib.sha256(self.args.film.read_bytes()).hexdigest()
        with patch("build.duration", return_value=100.0), patch("build.GARDEN_FILM", digest):
            single = self.page()
        page = (self.args.out / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'assets/film.mp4?v={digest[:12]}', page)
        self.assertIn("assets/film.webm?v=", page)
        self.assertEqual(single.count("data:video/webm"), 1)
        poster = self.args.out / "assets/cover.webp"
        self.assertEqual(poster.read_bytes(), (ROOT / "site/film/rosemary.webp").read_bytes())
        for html in (page, single):
            self.assertIn("Codex supplied the circle", html)
            self.assertIn("Synthetic voice and input", html)
            self.assertIn("The fix gives each search a number.", html)
            self.assertIn("<em>The selected rectangle", html)
            self.assertNotIn("line:10%", html)

    def test_probe_preserves_subsecond_video_lengths(self):
        for value in ("2.500000", "2.508000"):
            with patch("build.subprocess.run") as run:
                run.return_value.stdout = ('{"streams":[{"codec_name":"h264"}],'
                                           '"format":{"duration":"' + value + '"}}')
                self.assertEqual(duration(self.root / "film.mp4"), float(value))

    def test_video_padding_across_rounding_boundary(self):
        self.args.film = self.root / "film.mp4"
        self.args.film.write_bytes(b"reviewed take")
        self.args.webm = self.root / "film.webm"
        self.args.webm.write_bytes(b"same cut, different padding")
        self.args.captions = ROOT / "site/film/rosemary.vtt"
        with patch("build.duration", side_effect=[2.500, 2.508]):
            page = self.page()
        self.assertIn('class="duration">0:03</span>', page)
        self.assertEqual(page.count("data:video/webm"), 1)

    def test_transcript_includes_tab_and_multiline_scene_notes(self):
        vtt = self.root / "notes.vtt"
        vtt.write_text("\ufeffWEBVTT\n\n\nNOTE\nThe <slow> arrow\nfinishes last.\n\n"
                       "00:00.000 --> 00:01.000\nCircle it.\n\n"
                       "NOTE\tThe circle turns teal.\n\nNOTE\n\n"
                       "00:01.000 --> 00:02.000\nKeep it.\n")
        self.assertEqual(transcript(vtt), "<p><em>The &lt;slow&gt; arrow\nfinishes last.</em></p>\n"
                         "<p>Circle it.</p>\n<p><em>The circle turns teal.</em></p>\n"
                         "<p>Keep it.</p>")

    def test_release_pin_does_not_move_the_walkthrough_to_an_older_tag(self):
        self.args.pages = True
        self.args.project = "owner/app@v0.5.1"
        local = self.page()
        self.assertNotIn("data-doc", local)
        page = (self.args.out / "index.html").read_text(encoding="utf-8")
        repo = "https://github.com/owner/app"
        self.assertIn(f'href="{repo}/releases/tag/v0.5.1"', page)
        self.assertIn(f'href="{repo}/blob/v0.5.1/INSTALL.md"', page)
        for path in ["examples/search/search.test.mjs", "paper/models/README.md", "proofs/RESULTS.md"]:
            self.assertIn(f'href="{repo}/blob/main/{path}"', page)
            self.assertNotIn(f'href="{repo}/blob/v0.5.1/{path}"', page)

    def test_reject_different_video_lengths(self):
        self.args.film = self.root / "full.mp4"
        self.args.film.write_bytes(b"full film")
        self.args.webm = self.root / "partial.webm"
        self.args.captions = ROOT / "site/film/rosemary.vtt"
        self.args.webm.write_bytes(b"partial film")
        for other in (65.0, 100.4):
            with self.subTest(seconds=other), patch("build.duration", side_effect=[100.0, other]):
                with self.assertRaisesRegex(ValueError, "same cut"):
                    self.page()
            self.assertFalse(self.args.out.exists())

    def test_incomplete_film_fails_before_writing(self):
        self.args.poster = ROOT / "site/film/rosemary.webp"
        with self.assertRaisesRegex(ValueError, "matching captions"):
            self.page()
        self.args.film = self.root / "preview.mp4"
        with self.assertRaisesRegex(ValueError, "matching captions"):
            self.page()
        self.assertFalse(self.args.out.exists())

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
