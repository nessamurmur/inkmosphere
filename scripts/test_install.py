"""Offline checks for the single-command installer. Never install to the user's home."""

import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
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
    def test_linux_x64_prefers_native_and_needs_no_web_toolchain(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(install.platform, "system", return_value="Linux"), \
                patch.object(install.platform, "machine", return_value="x86_64"), \
                patch.object(install.shutil, "which", side_effect=lambda tool: None if tool in {"go", "esbuild"} else tool), \
                patch.object(install.subprocess, "run") as run, contextlib.redirect_stdout(io.StringIO()) as output:
            opts = argparse.Namespace(project=Path(tmp), archive=None, sha256=None, dry_run=True, portable=False)
            install.install(opts)
            run.assert_not_called()
            self.assertIn("Rust", output.getvalue())
            self.assertIn("Gleam", output.getvalue())
            self.assertNotIn("sample", output.getvalue())
            self.assertEqual(list(Path(tmp).iterdir()), [])
            opts.dry_run = False
            install.install(opts)
            build, link = run.call_args_list
            self.assertEqual(build.args[0][:2], ["bash", "scripts/package-linux.sh"])
            self.assertEqual(Path(link.args[0][2]), Path(build.args[0][2]) / "install.py")
            self.assertEqual(link.args[0][3:], ["--project", str(Path(tmp).resolve())])

    def test_portable_source_install_for_each_desktop_target(self):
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
                opts = argparse.Namespace(project=project,archive=None,sha256=None,dry_run=True,
                                          portable=target == "linux/amd64")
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
            opts=argparse.Namespace(project=Path(tmp),archive=None,sha256=None,dry_run=False,portable=True)
            with self.assertRaisesRegex(ValueError,"cargo, rustc, go, esbuild"):
                install.install(opts)
            self.assertEqual(list(Path(tmp).iterdir()),[])
            run.assert_not_called()

    def test_prebuilt_linux_archive_skips_all_compilers(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(install.platform, "system", return_value="Linux"), \
                patch.object(install.platform, "machine", return_value="x86_64"), \
                patch.object(install.shutil, "which", return_value=None), \
                patch.object(install.subprocess, "run") as run, contextlib.redirect_stdout(io.StringIO()) as output:
            archive = Path(tmp) / "Linux.zip"
            beams = [(f"Inkmosphere/runtime/sheet/gleam@{n}.beam", b"beam") for n in range(270)]
            data = example(("Inkmosphere/install.py", b"installer"),
                           ("Inkmosphere/runtime/sheet.sh", b"worker"), *beams).read()
            archive.write_bytes(data)
            opts = argparse.Namespace(project=None, archive=archive, sha256=hashlib.sha256(data).hexdigest(), dry_run=True)
            install.install(opts)
            run.assert_not_called()
            self.assertIn("native", output.getvalue())
            opts.dry_run = False
            with patch.object(install.platform, "machine", return_value="aarch64"), self.assertRaises(ValueError):
                install.install(opts)
            run.assert_not_called()
            install.install(opts)
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0][:2], [sys.executable, "-IB"])
            self.assertEqual(Path(run.call_args.args[0][2]).name, "install.py")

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


@unittest.skipUnless(sys.platform == "linux" and install.platform.machine().lower() in ("x86_64", "amd64"),
                     "Linux x64 application installer")
class NativePackage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "Art #3 $5 10%"
        self.home.mkdir()
        self.project = self.root / "Project #3"
        self.project.mkdir()
        self.menu = self.home / "local/applications/inkmosphere.desktop"
        self.link = self.project / ".opencode/plugins/inkmosphere.js"
        self.install = self.package("0.4.0", 10)

    def package(self, version, build, check=0):
        package = self.root / f"{version}-{build}"
        package.mkdir()
        # A local executable with just the two entry points the installer needs.
        data = {
            "inkmosphere": f"""#!/usr/bin/env python3
# build {build}
import json, sys
if sys.argv[1:] == ["--check"]:
    sys.exit({check})
assert sys.argv[1:] == ["mcp"]
methods = [json.loads(line)["method"] for line in sys.stdin]
assert methods == ["initialize", "notifications/initialized", "tools/list"]
info = dict(name="inkmosphere", version="{version}")
tools = [dict(name=n) for n in "read_sheet read_ink propose_ink propose_edit reply_on_paper".split()]
print(json.dumps(dict(id=1,result=dict(serverInfo=info))))
print(json.dumps(dict(id=2,result=dict(tools=tools))))
""",
            "version.json": json.dumps(dict(version=version, build=build)),
            "runtime/sheet.sh": "#!/bin/sh",
            "planet.svg": "<svg/>",
            "opencode/index.js": "export default {}",
        }
        hashes = {}
        for name, contents in data.items():
            out = package / name
            out.parent.mkdir(exist_ok=True)
            out.write_bytes(contents.encode())
            hashes[name] = hashlib.sha256(out.read_bytes()).hexdigest()
        script = (install.ROOT / "scripts/native_install.py").read_text()
        (package / "install.py").write_text(script.replace("PINS = None", "PINS = " + repr(hashes)))
        (package / "untouched.paper").write_bytes(b"local drawing")
        return package / "install.py"

    def invoke(self, *args, ok=True, script=None):
        result = subprocess.run([sys.executable, "-IB", script or self.install, "--project", self.project, *args],
                                env=dict(PATH=os.environ["PATH"], HOME=str(self.home),
                                         XDG_DATA_HOME=str(self.home / "local")),
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result.stdout

    def test_link_install_reinstall_upgrade_and_unlink(self):
        self.invoke("--dry-run")
        self.assertEqual(list(self.home.iterdir()) + list(self.project.iterdir()), [])
        earlier = self.package("0.2.0-alpha.4", 6)
        self.invoke(script=earlier)
        old = self.link.read_bytes()
        for _ in range(2):
            output = self.invoke()
            self.assertIn("/paper", output)
            self.assertIn("install --codex", output)
            self.assertNotIn("sample", output)
            self.assertNotIn(str(self.home), self.link.read_text())
            self.assertIn("0.4.0-linux-amd64-", self.link.read_text())
            self.assertIn("0.4.0-linux-amd64-", self.menu.read_text())
        self.assertNotEqual(old, self.link.read_bytes())
        self.invoke(script=self.package("0.4.0", 11), ok=False)
        self.invoke(script=earlier, ok=False)
        self.invoke("--unlink", script=earlier, ok=False)
        self.invoke("--unlink")
        self.invoke("--unlink")
        self.assertFalse(self.link.exists())
        self.assertTrue(self.menu.is_file())
        self.assertFalse(list(self.home.rglob("*.paper")))
        self.assertEqual(len(list(self.home.rglob("inkmosphere"))), 2)

    def test_codex_opt_in_keeps_other_settings_and_forwards_the_display(self):
        import tomllib
        config = self.home / ".codex/config.toml"
        config.parent.mkdir()
        original = b'# preserved\n[mcp_servers.notes]\ncommand = "notes"'
        config.write_bytes(original)
        self.invoke()
        self.invoke("--codex", "--dry-run")
        self.assertEqual(config.read_bytes(), original)
        self.invoke("--codex")
        first = config.read_bytes()
        self.invoke("--codex")
        self.assertEqual(config.read_bytes(), first)
        self.assertTrue(first.startswith(original))
        server = tomllib.loads(first.decode())["mcp_servers"]["inkmosphere"]
        self.assertEqual(server["args"], ["mcp", "--desktop"])
        self.assertTrue(Path(server["command"]).is_file())
        self.assertIn("DISPLAY", server["env_vars"])
        self.assertIn("WAYLAND_DISPLAY", server["env_vars"])
        self.assertIn("XDG_RUNTIME_DIR", server["env_vars"])
        newer = self.package("0.5.0", 11)
        self.invoke("--codex", script=newer)
        self.assertIn(b"0.5.0-linux-amd64-", config.read_bytes())
        self.invoke("--codex", "--unlink", script=newer)
        self.assertEqual(config.read_bytes(), original)

    def test_codex_disabled_configuration_is_untouched(self):
        config = self.home / ".codex/config.toml"
        config.parent.mkdir()
        prior = b'[mcp_servers.inkmosphere]\ncommand = "my-paper"\nenabled = false\n'
        config.write_bytes(prior)
        self.invoke("--codex", ok=False)
        self.invoke("--codex", "--unlink", ok=False)
        self.assertEqual(config.read_bytes(), prior)
        self.assertFalse(self.link.exists())
        self.assertFalse(self.menu.exists())

    def test_refuses_conflicts_redirects_and_changed_files(self):
        config = self.project / "opencode.json"
        config.write_text('{"mcp": {"Inkmosphere": {"enabled": false}}}')
        self.invoke(ok=False)
        self.assertFalse(self.link.exists())
        config.write_text('{"name": "Inkmosphere trial"}')
        other = self.root / "other"
        other.mkdir()
        self.link.parent.parent.symlink_to(other)
        self.invoke(ok=False)
        self.assertEqual(list(other.iterdir()), [])
        self.link.parent.parent.unlink()
        self.invoke()
        self.link.write_text("custom")
        self.invoke(ok=False)
        self.invoke("--unlink", ok=False)
        self.assertEqual(self.link.read_text(), "custom")
        self.link.unlink()
        runtime, = self.home.rglob("sheet.sh")
        runtime.write_text("changed")
        self.invoke(ok=False)
        self.assertFalse(self.link.exists())
        self.assertEqual(runtime.read_text(), "changed")

    def test_failed_worker_or_damaged_package_leaves_link_untouched(self):
        self.invoke()
        link = self.link.read_bytes()
        menu = self.menu.read_bytes()
        self.invoke(script=self.package("0.5.0", 11, check=1), ok=False)
        newer = self.package("0.6.0", 12)
        (newer.parent / "opencode/index.js").write_text("changed")
        self.invoke("--dry-run", script=newer, ok=False)
        self.invoke(script=newer, ok=False)
        self.assertEqual(self.link.read_bytes(), link)
        self.assertEqual(self.menu.read_bytes(), menu)

    def test_changed_earlier_executable_prevents_an_automatic_upgrade(self):
        self.invoke(script=self.package("0.2.0-alpha.4", 6))
        former = self.link.read_bytes()
        executable, = self.home.rglob("inkmosphere")
        executable.write_bytes(b"custom build")
        self.invoke(ok=False)
        self.assertEqual(self.link.read_bytes(), former)
        self.assertEqual(executable.read_bytes(), b"custom build")


if __name__ == "__main__":
    unittest.main()
