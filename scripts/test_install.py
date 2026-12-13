"""Offline checks for the single-command installer. Never install to the user's home."""

import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install  # noqa: E402


def example(*extras, version=None, launcher="inkmosphere"):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, data in [("Inkmosphere/" + launcher, b"launcher"),
                           ("Inkmosphere/version.json", json.dumps(version or install.RELEASE).encode()),
                           *extras]:
            entry = zipfile.ZipInfo(name)
            mode = stat.S_IFLNK if data == b"link" else stat.S_IFREG
            entry.external_attr = (mode | 0o644) << 16
            archive.writestr(entry, data)
    stream.seek(0)
    return stream


class Installer(unittest.TestCase):
    def test_source_install_for_each_desktop_target(self):
        # Simulate each OS identity and intercept just the two subprocesses.
        # The ZIP handling and project argument construction are real.
        for system,cpu,target,label in [
                ("Linux","x86_64","linux/amd64","Linux-x64"),
                ("Linux","i686","linux/386","Linux-x86"),
                ("Linux","armv7l","linux/arm","Linux-ARMv7"),
                ("Linux","aarch64","linux/arm64","Linux-ARM64"),
                ("Windows","AMD64","windows/amd64","Windows-x64"),
                ("Windows","x86","windows/386","Windows-x86"),
                ("Windows","ARM64","windows/arm64","Windows-ARM64"),
                ("Darwin","arm64","darwin/arm64","macOS-ARM64")]:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmp:
                project = Path(tmp)/"Diagram #1 – client & worker"
                project.mkdir()
                opts = argparse.Namespace(project=project,archive=None,sha256=None,dry_run=True)
                calls = []

                def intercept(args, **options):
                    self.assertTrue(options["check"])
                    self.assertFalse(options.get("shell"))
                    if not calls:
                        self.assertEqual(options["cwd"], install.ROOT)
                        self.assertEqual(args, [sys.executable, "-IB", "-X", "utf8", "portable/build.py", target])
                        dist = Path(options["env"]["PAPER_DIST"])
                        dist.mkdir()
                        (dist/f"Inkmosphere-{label}.zip").write_bytes(example(launcher=install.launcher(target)).read())
                    else:
                        executable = Path(args[0])
                        self.assertTrue(executable.as_posix().endswith("/Inkmosphere/"+install.launcher(target)))
                        self.assertEqual(executable.read_bytes(), b"launcher")
                        self.assertEqual(args[1:], ["install","--project",str(project.resolve())])
                    calls.append(args)

                with patch.object(install.platform,"system",return_value=system), \
                        patch.object(install.platform,"machine",return_value=cpu), \
                        patch.object(install.shutil,"which",side_effect=lambda n:n if n in {"go","cargo","rustc","esbuild"} else None), \
                        patch.object(install.subprocess,"run",side_effect=intercept), \
                        contextlib.redirect_stdout(io.StringIO()) as output:
                    install.install(opts)
                    self.assertIn(label,output.getvalue())
                    self.assertEqual(calls,[])
                    opts.dry_run=False
                    install.install(opts)
                    self.assertEqual(len(calls),2)
                    self.assertFalse(Path(calls[1][0]).exists())
                    self.assertEqual(list(project.iterdir()),[])

    def test_missing_compiler_does_not_touch_project(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(install.subprocess, "run") as run, \
                patch.object(install.shutil,"which",return_value=None):
            opts=argparse.Namespace(project=Path(tmp),archive=None,sha256=None,dry_run=False)
            with self.assertRaisesRegex(ValueError,"cargo, rustc, go, esbuild"):
                install.install(opts)
            self.assertEqual(list(Path(tmp).iterdir()),[])
            run.assert_not_called()

    def test_targets(self):
        for system, cpu, expected in [
                ("Linux", "x86_64", "Linux-x64"), ("Linux", "i686", "Linux-x86"),
                ("Linux", "aarch64", "Linux-ARM64"), ("Linux", "armv7l", "Linux-ARMv7"),
                ("Windows", "AMD64", "Windows-x64"), ("Windows", "x86", "Windows-x86"),
                ("Windows", "ARM64", "Windows-ARM64"), ("Darwin", "arm64", "macOS-ARM64")]:
            self.assertEqual(install.platform_target(system, cpu)[1], expected)
        for pair in [("Darwin", "x86_64"), ("Linux", "mips"), ("iOS", "arm64")]:
            with self.assertRaises(ValueError):
                install.platform_target(*pair)

    def test_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = install.unpack(example(("Inkmosphere/example/worker.py", b"test")),
                                    Path(tmp), "linux/amd64")
            self.assertEqual(binary.read_bytes(), b"launcher")
            self.assertTrue(os.access(binary, os.X_OK))
            self.assertEqual((binary.parent / "example/worker.py").read_bytes(), b"test")

    def test_bad_entry_rejected_before_writes(self):
        for name in ["../escape", "/etc/not-an-entry", "other/version.json", "Inkmosphere/../a",
                     "Inkmosphere/a/../../b", "Inkmosphere/c:device", "Inkmosphere/nul.txt",
                     "Inkmosphere/a\\other", "Inkmosphere/INKMOSPHERE", "Inkmosphere/COM1",
                     "Inkmosphere/extra.", "Inkmosphere/link"]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(ValueError):
                    install.unpack(example((name, b"link" if name.endswith("/link") else b"bad")),
                                   Path(tmp), "linux/amd64")
                self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_wrong_version_and_system(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                install.unpack(example(version={"version": "old"}), Path(tmp), "linux/amd64")
            with self.assertRaises(ValueError):
                install.unpack(example(), Path(tmp), "windows/amd64")
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_bad_checksum_never_starts_launcher(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(install.subprocess, "run") as run:
            archive = Path(tmp) / "package.zip"
            archive.write_bytes(example().read())
            opts = argparse.Namespace(project=Path(tmp), archive=archive, sha256="0" * 64, dry_run=False)
            with self.assertRaisesRegex(ValueError, "checksum"):
                install.install(opts)
            opts.sha256 = None
            with self.assertRaisesRegex(ValueError, "--sha256"):
                install.install(opts)
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
