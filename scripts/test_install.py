import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "portable")]
import build
import embed
import install
from inventory import inventory
import package as desktop
import release

DESKTOPS = [
    ("Linux", "x86_64", "linux/amd64", "Linux-x64"),
    ("Linux", "aarch64", "linux/arm64", "Linux-ARM64"),
    ("Linux", "armv7l", "linux/arm", "Linux-ARMv7"),
    ("Linux", "i686", "linux/386", "Linux-x86"),
    ("Windows", "AMD64", "windows/amd64", "Windows-x64"),
    ("Windows", "ARM64", "windows/arm64", "Windows-ARM64"),
    ("Windows", "x86", "windows/386", "Windows-x86"),
    ("Darwin", "arm64", "darwin/arm64", "macOS-ARM64"),
]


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
                patch.object(install.shutil, "which", side_effect=lambda tool: None if tool in {"zig", "esbuild"} else tool), \
                patch.object(install.subprocess, "run") as run, contextlib.redirect_stdout(io.StringIO()) as output:
            opts = argparse.Namespace(project=Path(tmp), archive=None, sha256=None, dry_run=True, portable=False)
            install.install(opts)
            run.assert_not_called()
            self.assertIn("Blood", output.getvalue())
            self.assertNotIn("sample", output.getvalue())
            self.assertEqual(list(Path(tmp).iterdir()), [])
            opts.dry_run = False
            install.install(opts)
            build, link = run.call_args_list
            self.assertEqual(build.args[0][:2], ["bash", "scripts/package-linux.sh"])
            self.assertEqual(Path(link.args[0][0]), Path(build.args[0][2]) / "inkmosphere")
            self.assertEqual(link.args[0][1:], ["install", "--project", str(Path(tmp).resolve())])

    def test_portable_source_install_for_each_desktop_target(self):
        for system,cpu,target,label in DESKTOPS:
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
                        patch.object(install.shutil,"which",side_effect=lambda n:n if n in {"blood","clang","wasm-ld","zig","esbuild"} else None), \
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
            with self.assertRaisesRegex(ValueError,"blood, clang, wasm-ld, zig, esbuild"):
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
            data = example(("Inkmosphere/native.json", b'{"edition":"native"}'),
                           ("Inkmosphere/files.json", b"{}")).read()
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
            self.assertEqual(Path(run.call_args.args[0][0]).name, "inkmosphere")
            self.assertEqual(run.call_args.args[0][1:], ["install"])

    def test_native_client_options_are_explicit_and_forwarded(self):
        with patch.object(install.platform, "system", return_value="Linux"), \
                patch.object(install.platform, "machine", return_value="x86_64"), \
                patch.object(install.shutil, "which", side_effect=lambda name: name), \
                patch.object(install.subprocess, "run") as run, contextlib.redirect_stdout(io.StringIO()) as output:
            opts = argparse.Namespace(project=None, archive=None, sha256=None, dry_run=True, portable=False,
                                      codex=True, claude_code=True, claude_desktop=True)
            install.install(opts)
            run.assert_not_called()
            for client in ("ChatGPT Desktop", "Codex CLI", "Claude Code", "Claude Desktop"):
                self.assertIn(client, output.getvalue())
            self.assertNotIn("OpenCode", output.getvalue())
            opts.dry_run = False
            install.install(opts)
            self.assertEqual(run.call_args.args[0][2:], ["--codex", "--claude-code", "--claude-desktop"])
            opts.portable = True
            opts.codex = False
            with self.assertRaisesRegex(ValueError, "native Linux x64"):
                install.install(opts)

    def test_targets(self):
        for system, cpu, target, label in DESKTOPS:
            self.assertEqual(install.platform_target(system, cpu), (target, label))
        for pair in [("Darwin", "x86_64"), ("Linux", "mips"), ("iOS", "arm64"), ("Windows", "armv7l")]:
            with self.assertRaises(ValueError):
                install.platform_target(*pair)

    def test_every_desktop_target_is_built_and_released(self):
        self.assertCountEqual(build.plan(["all"]), [target for _, _, target, _ in DESKTOPS])
        self.assertEqual(release.WEB_TARGETS, (*(label for *_, label in DESKTOPS), "Android", "iOS-Xcode"))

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


class PortableResources(unittest.TestCase):
    def test_packager_writes_the_section_that_the_blood_launcher_tests_read(self):
        companions = {"speech/model.tar.gz": (b"model.tar.gz", False), "open-example.sh": (b"open-example.sh", True)}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = root / "host/assets"
            assets.mkdir(parents=True)
            (root / "host/version.json").write_bytes(b"version.json")
            for name in embed.ASSETS:
                (assets / name).write_bytes(name.encode())
            with patch.object(desktop, "__file__", str(root / "package.py")), \
                    patch.object(desktop, "contents", return_value=("inkmosphere", companions)), \
                    patch.object(sys, "argv", ["package.py", tmp, "manifest"]), patch.object(embed, "HERE", root):
                desktop.main()
                section = embed.pack("linux/amd64", assets, root / "host/bundle.json")
        self.assertIn(json.dumps(section.decode()), (ROOT / "paper/host/packed_tests.blood").read_text())


@unittest.skipUnless(sys.platform == "linux" and install.platform.machine().lower() in ("x86_64", "amd64"),
                     "Linux x64 application installer")
class NativePackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["bash", "scripts/build.sh", "target/blood/setupfixture", "--dev", "setupfixture.main"],
                       cwd=install.ROOT, check=True)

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

    def package(self, version, build, check=0, desktop=True, server=None):
        package = self.root / f"{version}-{build}"
        package.mkdir()
        data = {
            "inkmosphere": f"""#!/usr/bin/env python3
# build {build}
import json, sys
if sys.argv[1:] == ["--version"]:
    print("Inkmosphere {version}")
    sys.exit(0)
if sys.argv[1:] == ["--check"]:
    sys.exit({check})
assert sys.argv[1:] in (["mcp"], ["mcp", "--desktop"])
methods = [json.loads(line)["method"] for line in sys.stdin]
assert methods == ["initialize", "notifications/initialized", "tools/list"]
info = dict(name="inkmosphere", version="{server or version}")
tools = [dict(name=n) for n in "read_sheet read_ink propose_ink propose_edit reply_on_paper".split()]
if {desktop} and "--desktop" in sys.argv:
    tools.append(dict(name="open_paper"))
print(json.dumps(dict(id=1,result=dict(serverInfo=info))))
print(json.dumps(dict(id=2,result=dict(tools=tools))))
""",
            "version.json": json.dumps(dict(version=version, build=build)),
            "native.json": '{"edition":"native"}',
            "opencode/connected.mjs": "export function connection() {}",
            "planet.svg": "<svg/>",
            "opencode/index.js": "export default {}",
            "opencode/abi.mjs": "export function session() {}",
            "opencode/client.wasm": "module",
            "paper/SKILL.md": f"---\nname: paper\ndescription: Open Inkmosphere {version}\n---\nUse open_paper.",
            "paper/agents/openai.yaml": 'interface:\n  display_name: "Paper"\n',
        }
        for name, contents in data.items():
            out = package / name
            out.parent.mkdir(exist_ok=True)
            out.write_bytes(contents.encode())
        inventory(package)
        (package / "untouched.paper").write_bytes(b"local drawing")
        return package / "inkmosphere"

    def invoke(self, *args, ok=True, script=None, project=True, **env):
        link = ["--project", self.project] if project else []
        binary = script or self.install
        fixture = install.ROOT / "target/blood/setupfixture"
        version = json.loads((binary.parent / "version.json").read_bytes())["version"]
        result = subprocess.run([fixture, binary, version, "install", *link, *args],
                                env=dict(PATH=os.environ["PATH"], HOME=str(self.home),
                                         XDG_DATA_HOME=str(self.home / "local")) | env,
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
            self.assertNotIn("Codex", output)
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

    def test_migrate_original_desktop_layout_once(self):
        options = ("--codex", "--claude-code", "--claude-desktop")
        self.invoke(*options)
        old, = self.home.rglob("inkmosphere")
        original = self.link.read_bytes()
        app = self.install
        app.write_bytes(app.read_bytes() + b"\n# new executable\n")
        (app.parent/"files.json").unlink()
        inventory(app.parent)
        self.invoke(*options, ok=False)
        self.assertEqual(original, self.link.read_bytes())
        (old.parent/"native.json").unlink()
        (old.parent/"runtime").mkdir()
        (old.parent/"runtime/sheet.sh").write_text("#!/bin/sh")
        (old.parent/"install.py").write_text("# previous installer")
        self.invoke(*options, ok=False)
        self.assertEqual(original, self.link.read_bytes())
        new = self.package("0.6.0", 13)
        self.invoke(*options, script=new)
        self.assertNotEqual(original, self.link.read_bytes())
        self.assertTrue(old.is_file())
        migrated = self.link.read_bytes()
        self.invoke(*options, ok=False)
        self.assertEqual(migrated, self.link.read_bytes())
        self.invoke(*options, "--unlink", script=new)
        self.assertFalse(self.link.exists())

    def test_codex_opt_in_keeps_other_settings_and_forwards_the_display(self):
        import tomllib
        config = self.home / ".codex/config.toml"
        skill = config.parent / "skills/paper/SKILL.md"
        metadata = skill.parent / "agents/openai.yaml"
        config.parent.mkdir()
        original = b'# preserved\n[mcp_servers.notes]\ncommand = "notes"'
        config.write_bytes(original)
        self.invoke()
        self.invoke("--codex", "--dry-run")
        self.assertEqual(config.read_bytes(), original)
        self.assertFalse(skill.exists())
        self.assertFalse(metadata.exists())
        output = self.invoke("--codex", project=False)
        self.assertNotIn("OpenCode", output)
        self.assertIn("@paper", output)
        self.assertIn("$paper", output)
        self.assertEqual(skill.read_bytes(), (self.install.parent / "paper/SKILL.md").read_bytes())
        self.assertEqual(metadata.read_bytes(), (self.install.parent / "paper/agents/openai.yaml").read_bytes())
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
        self.assertIn("0.5.0", skill.read_text())
        self.invoke("--codex", "--unlink", script=newer)
        self.assertEqual(config.read_bytes(), original)
        self.assertFalse(skill.exists())
        self.assertFalse(metadata.exists())

    def test_claude_code_and_desktop_link_upgrade_and_unlink_independently(self):
        code = self.home / ".claude.json"
        skill = self.home / ".claude/skills/paper/SKILL.md"
        desktop = self.home / ".config/Claude/claude_desktop_config.json"
        desktop.parent.mkdir(parents=True)
        settings = {"preferences": {"quiet": False}, "mcpServers": {"other": {"command": "leave-alone"}}}
        for path in code, desktop:
            path.write_text(json.dumps(settings))
        self.invoke("--claude-code", "--claude-desktop", "--dry-run", project=False)
        self.assertFalse(skill.exists())
        self.assertFalse(self.menu.exists())
        output = self.invoke("--claude-code", project=False)
        self.assertIn("/paper", output)
        self.assertNotIn("OpenCode", output)
        self.assertEqual(desktop.read_text(), json.dumps(settings))
        self.assertFalse((self.home / ".codex").exists())
        self.assertIn("open_paper", skill.read_text())
        output = self.invoke("--claude-desktop", project=False)
        self.assertIn("Open an Inkmosphere paper", output)
        self.assertIn("paper.zip", output)
        self.assertNotIn("/paper", output)
        self.assertFalse(self.link.exists())
        first = [p.read_bytes() for p in (code, desktop, skill)]
        self.invoke("--claude-code", "--claude-desktop", project=False)
        self.assertEqual(first, [p.read_bytes() for p in (code, desktop, skill)])
        newer = self.package("0.5.0", 11)
        self.invoke("--claude-code", "--claude-desktop", script=newer, project=False)
        for path in code, desktop:
            updated = json.loads(path.read_bytes())
            server = updated["mcpServers"].pop("inkmosphere")
            self.assertIn("0.5.0-linux-amd64-", server["command"])
            self.assertTrue(Path(server["command"]).is_file())
            self.assertEqual(server["args"], ["mcp", "--desktop"])
            if path == code:
                self.assertEqual(server["type"], "stdio")
            self.assertEqual(updated, settings)
        self.assertIn("0.5.0", skill.read_text())
        for _ in range(2):
            self.invoke("--claude-code", "--unlink", script=newer, project=False)
        self.assertEqual(json.loads(code.read_bytes()), settings)
        self.assertFalse(skill.exists())
        self.assertIn("inkmosphere", json.loads(desktop.read_bytes())["mcpServers"])
        self.invoke("--claude-desktop", "--unlink", script=newer, project=False)
        self.assertEqual(json.loads(desktop.read_bytes()), settings)

    def test_custom_client_homes_and_changed_skill(self):
        codex = self.home / "alt-codex"
        claude = self.home / "alt-claude"
        config = self.home / "alt-config"
        env = dict(CODEX_HOME=codex, CLAUDE_CONFIG_DIR=claude, XDG_CONFIG_HOME=config)
        clients = ("--codex", "--claude-code", "--claude-desktop")
        self.invoke(*clients, **env)
        self.assertTrue((codex / "skills/paper/SKILL.md").is_file())
        self.assertTrue((claude / ".claude.json").is_file())
        self.assertTrue((config / "Claude/claude_desktop_config.json").is_file())
        self.assertFalse((self.home / ".claude.json").exists())
        skill = claude / "skills/paper/SKILL.md"
        skill.write_bytes(b"custom")
        for options in ((), ("--unlink",)):
            self.invoke(*clients, *options, **env, ok=False)
            self.assertTrue(self.link.exists())
            self.assertIn("inkmosphere", (codex / "config.toml").read_text())
            self.assertEqual(skill.read_bytes(), b"custom")

    def test_conflicts_are_preflighted_before_any_install(self):
        for option, name, content in [
                ("--claude-code", ".claude/skills", "user file"),
                ("--claude-code", ".claude/commands/paper.md", "user command"),
                ("--codex", ".agents/skills/paper/SKILL.md", "user skill"),
                ("--codex", ".codex/skills/paper/agents/openai.yaml", "user metadata"),
                ("--claude-code", ".claude.json", '{"mcpServers":{"inkmosphere":{"disabled":true}}}'),
                ("--claude-desktop", ".config/Claude/claude_desktop_config.json", "invalid json")]:
            with self.subTest(path=name):
                path = self.home / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content)
                self.invoke(option, ok=False)
                self.assertFalse(self.menu.exists())
                self.assertFalse(self.link.exists())
                self.assertFalse((self.home / ".inkmosphere").exists())
                self.assertEqual(path.read_text(), content)
                path.unlink()

    def test_invalid_or_duplicate_configuration_is_untouched(self):
        for name, option, document in [
            (".claude.json", "--claude-code", '{"x":{"q":1,"q":2}}'),
            (".claude.json", "--claude-code", '{"mcpServers":{},"mcpServers":{}}'),
            (".claude.json", "--claude-code", '{"mcpServers":[]}'),
            (".codex/config.toml", "--codex", 'x=1\nx=2'),
            (".codex/config.toml", "--codex", 'mcp_servers = []'),
        ]:
            with self.subTest(name=name, document=document):
                path = self.home / name
                path.parent.mkdir(exist_ok=True)
                path.write_text(document)
                self.invoke(option, ok=False)
                self.assertEqual(path.read_text(), document)
                self.assertFalse(self.link.exists())
                self.assertFalse(self.menu.exists())
                path.unlink()

    def test_conflicting_and_encoded_plugin_references(self):
        config = self.project / "opencode.json"
        for plugin in ["inkmosphere", "./old/Inkmosphere%2Fopencode/", {"package": "INKMOSPHERE.js"}]:
            config.write_text(json.dumps({"plugins": [plugin]}))
            self.invoke(ok=False)
            self.assertFalse(self.link.exists())
            self.assertFalse(self.menu.exists())

    def test_unwritable_skill_directory_restores_earlier_links(self):
        locked = self.home / ".claude/skills"
        locked.mkdir(parents=True, mode=0o500)
        if os.access(locked, os.W_OK):
            self.skipTest("The test account can write to a read-only directory.")
        code = self.home / ".claude.json"
        code.write_bytes(b'{"theme": "light"}')
        self.invoke("--codex", "--claude-code", ok=False)
        self.assertEqual(code.read_bytes(), b'{"theme": "light"}')
        self.assertFalse((self.home / ".codex/config.toml").exists())
        self.assertFalse((self.home / ".codex/skills/paper/SKILL.md").exists())
        self.assertFalse(self.link.exists())
        self.assertFalse(self.menu.exists())

    def test_five_tools_are_not_enough_to_open_a_paper(self):
        missing = self.package("0.5.0", 11, desktop=False)
        for client in ("--codex", "--claude-code", "--claude-desktop"):
            self.invoke(client, ok=False, script=missing, project=False)
        self.assertFalse(self.menu.exists())
        self.assertFalse(list(self.home.rglob("skills")))

    def test_a_server_from_another_version_is_never_linked(self):
        mixed = self.package("0.5.0", 11, server="0.4.0")
        self.invoke(script=mixed, ok=False)
        self.invoke("--codex", script=mixed, ok=False, project=False)
        self.assertFalse(self.link.exists())
        self.assertFalse(self.menu.exists())
        self.assertFalse((self.home / ".codex").exists())

    def linked_home(self):
        actual = self.home.rename(self.root / "actual home")
        self.home.symlink_to(actual)
        return actual

    def test_a_linked_home_installs_upgrades_and_unlinks_in_the_real_folder(self):
        import tomllib
        clients = ("--codex", "--claude-code", "--claude-desktop")
        actual = self.linked_home()
        self.assertIn(f"Would install {actual}/.inkmosphere/versions/", self.invoke(*clients, "--dry-run"))
        self.assertEqual(list(actual.iterdir()) + list(self.project.iterdir()), [])
        config = actual / ".codex/config.toml"
        for package, version in ((self.install, "0.4.0"), (self.package("0.5.0", 11), "0.5.0")):
            self.invoke(*clients, script=package)
            binary, = actual.glob(f".inkmosphere/versions/{version}-*/inkmosphere")
            self.assertIn(f"Icon={binary.parent}/planet.svg",
                          (actual / "local/applications/inkmosphere.desktop").read_text())
            self.assertIn(binary.parent.name, self.link.read_text())
            linked = [tomllib.loads(config.read_text())["mcp_servers"]["inkmosphere"]["command"]]
            for name in (".claude.json", ".config/Claude/claude_desktop_config.json"):
                linked.append(json.loads((actual / name).read_bytes())["mcpServers"]["inkmosphere"]["command"])
            self.assertEqual(linked, [str(binary)] * 3)
        self.invoke("--claude-code", "--unlink", script=binary, project=False, HOME=str(actual))
        self.assertFalse((actual / ".claude/skills/paper/SKILL.md").exists())
        self.assertTrue(self.link.exists())
        self.invoke("--codex", "--claude-desktop", "--unlink", script=binary)
        self.assertFalse(self.link.exists())
        self.assertFalse((actual / ".codex/skills/paper/SKILL.md").exists())
        self.assertEqual(config.read_bytes(), b"")
        self.assertTrue(binary.is_file())
        self.assertTrue(self.home.is_symlink())

    def test_a_home_that_does_not_exist_yet_is_created(self):
        shutil.rmtree(self.home)
        self.home = self.home / "deeper/ada"
        self.invoke(project=False)
        self.assertTrue(next(self.home.rglob("inkmosphere.desktop")).is_file())
        self.assertEqual(len(list(self.home.glob(".inkmosphere/versions/*/inkmosphere"))), 1)

    def test_links_inside_a_linked_home_are_still_refused(self):
        actual = self.linked_home()
        other = self.root / "other"
        other.mkdir()
        for name in (".inkmosphere", ".codex", ".claude", ".config", ".local"):
            with self.subTest(name=name):
                (actual / name).symlink_to(other)
                self.invoke("--codex", "--claude-code", "--claude-desktop", ok=False, XDG_DATA_HOME="")
                (actual / name).unlink()
                self.assertEqual(list(other.iterdir()) + list(actual.iterdir()) + list(self.project.iterdir()), [])

    def test_a_linked_home_is_not_a_project(self):
        actual = self.linked_home()
        for project in (self.home, actual):
            self.invoke("--project", project, project=False, ok=False)
        self.assertEqual(list(actual.iterdir()), [])

    def test_a_linked_data_folder_is_still_refused(self):
        data, link = self.root / "data", self.menu.parent.parent
        data.mkdir()
        link.symlink_to(data)
        self.invoke(ok=False)
        self.assertEqual(list(data.iterdir()) + list(self.project.iterdir()), [])

    def release_package(self, **extras):
        checkout = Path(tempfile.mkdtemp(dir=self.root))
        app = checkout / "app"
        shutil.copytree(self.install.parent, app)
        version = install.RELEASE["version"]
        (app / "inkmosphere").write_text(f"""#!/bin/sh
case "$1" in
  --check) exit 0 ;;
  --version) echo "Inkmosphere {version}" ;;
  *) exec "{install.ROOT}/target/blood/setupfixture" "$0" "{version}" "$@" ;;
esac
""")
        (app / "inkmosphere").chmod(0o700)
        (app / "version.json").write_text(json.dumps(install.RELEASE))
        for name in ("paper.zip", "speech/libvosk.so", "THIRD-PARTY.txt", "speech/NOTICE.txt",
                     "speech/model/am/final.mdl"):
            path = app / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("stand-in")
        for name in ("files.json", "untouched.paper"):
            (app / name).unlink()
        for name, text in extras.items():
            if text is None:
                (app / name).unlink()
            else:
                (app / name).write_text(text)
        inventory(app)
        script = checkout / "scripts/package-linux.sh"
        script.parent.mkdir()
        script.write_text('cp -a app "$1"\n')
        assets = checkout / "assets"
        assets.mkdir()
        with contextlib.redirect_stdout(io.StringIO()):
            release.native_zip(checkout, assets, "0" * 40)

    def test_a_release_package_must_pass_its_own_installer(self):
        (self.home / ".inkmosphere").symlink_to(self.root)
        with patch.dict(os.environ, HOME=str(self.home)):
            self.release_package()
        for extras, reason in (({"planet.svg": None}, "Missing planet.svg"),
                               ({"a+b.txt": "voice"}, "Unexpected entry")):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, f"Linux-x64.zip.*{reason}"):
                self.release_package(**extras)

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
        runtime, = self.home.rglob("connected.mjs")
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
