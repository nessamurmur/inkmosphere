import hashlib
import io
from pathlib import Path
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "portable"))
import dependency

GOOD = b"pinned" * 5000
PIN = "9f83204239220813b83e600cc83c44c24c1038b455d7088ce6207adb2bf9b310"


class Downloads(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / "model.zip"

    def get(self, *replies):
        served = [reply if isinstance(reply, Exception) else io.BytesIO(reply) for reply in replies]
        with patch.object(dependency.urllib.request, "urlopen", side_effect=served) as fetch:
            try:
                self.assertEqual(dependency.get(self.path, "https://example.test/model.zip", PIN), self.path)
            finally:
                self.fetches = fetch.call_count
        self.assertEqual(self.path.read_bytes(), GOOD)
        self.assertEqual(list(self.folder.iterdir()), [self.path])

    def test_a_good_cached_file_needs_no_network(self):
        self.path.write_bytes(GOOD)
        self.get()

    def test_a_missing_or_damaged_cached_file_is_downloaded(self):
        for cached in (None, b"", GOOD[:5000], b"earlier pin"):
            with self.subTest(cached=cached and cached[:12]):
                self.path.unlink(missing_ok=True)
                if cached is not None:
                    self.path.write_bytes(cached)
                self.get(GOOD)

    def test_a_damaged_download_is_fetched_once_more(self):
        self.get(GOOD[:5000], GOOD)

    def test_two_wrong_downloads_name_the_file_and_both_digests(self):
        for cached in (None, b"damaged"):
            with self.subTest(cached=cached):
                if cached:
                    self.path.write_bytes(cached)
                with self.assertRaises(ValueError) as refusal:
                    self.get(b"tampered", b"tampered", GOOD)
                for detail in ("model.zip", PIN, hashlib.sha256(b"tampered").hexdigest()):
                    self.assertIn(detail, str(refusal.exception))
                self.assertEqual([p.read_bytes() for p in self.folder.iterdir()], [cached] if cached else [])

    def test_a_damaged_cached_file_without_a_network_names_the_file(self):
        self.path.write_bytes(b"damaged")
        with self.assertRaisesRegex(ValueError, "model.zip.*https://example.test/model.zip.*unreachable"):
            self.get(OSError("unreachable"))

    def test_an_interrupted_write_leaves_no_file(self):
        soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
        resource.setrlimit(resource.RLIMIT_FSIZE, (len(GOOD) // 2, hard))
        try:
            with self.assertRaises(OSError):
                self.get(GOOD)
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_a_damaged_speech_archive_is_packed_again(self):
        model, dest = self.path, self.folder / "model.tar.gz"
        with zipfile.ZipFile(model, "w") as archive:
            archive.writestr("vosk-model-small/am/final.mdl", b"speech")
        packed = "9937c817e8055893b9338e3c3a78fe44aa3d555d88b59f205ab337dfa941ac43"
        with patch.object(dependency, "SPEECH_ARCHIVE", packed):
            dependency.speech_archive(model, dest)
            good = dest.read_bytes()
            for damaged in (b"", good[:40], b"not an archive"):
                with self.subTest(damaged=damaged[:12]):
                    dest.write_bytes(damaged)
                    dependency.speech_archive(model, dest)
                    self.assertEqual(dest.read_bytes(), good)
        dest.unlink()
        with self.assertRaisesRegex(ValueError, f"model.tar.gz.*{dependency.SPEECH_ARCHIVE}.*{packed}"):
            dependency.speech_archive(model, dest)
        self.assertFalse(dest.exists())


class Bundler(unittest.TestCase):
    def prepare(self, version):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("dependency.py", "ios/prepare.py", "web/paper.css"):
                copy = root / "portable" / name
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / "portable" / name, copy)
            assets = root / "portable/host/assets"
            assets.mkdir(parents=True)
            (assets / "paper.wasm").write_bytes(b"module")
            (assets / "sample.json").write_text("[]")
            esbuild = root / "esbuild"
            esbuild.write_text(f'#!/bin/sh\nif [ "$1" = --version ]; then echo {version}; else echo bundled; fi\n')
            esbuild.chmod(0o755)
            result = subprocess.run([sys.executable, "-IB", root / "portable/ios/prepare.py"],
                                    env=dict(os.environ, PATH=f"{root}:{os.environ['PATH']}"),
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("bundled", (root / "portable/ios/generated/main.js").read_text())
            return result.stderr

    def test_the_expected_esbuild_is_quiet(self):
        self.assertEqual(self.prepare("0.25.12"), "")

    def test_another_esbuild_only_prints_a_warning(self):
        warning = self.prepare("0.21.5")
        self.assertIn("0.21.5", warning)
        self.assertIn("0.25.12", warning)


if __name__ == "__main__":
    unittest.main()
