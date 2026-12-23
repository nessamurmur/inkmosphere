"""Exercise the actual release ZIP and native binary inside an isolated account."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import zipfile


def check(package):
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        project = root / "client project #1"
        project.mkdir()
        home = root / 'Art "Café" #3 $5 10%'
        home.mkdir()
        env = dict(HOME=str(home), PATH=os.environ["PATH"])
        zip_path = root / "Inkmosphere.zip"
        with zipfile.ZipFile(zip_path, "x") as z:
            for path in sorted(package.rglob("*")):
                if path.is_file():
                    z.write(path, "Inkmosphere/" + path.relative_to(package).as_posix())
        with zipfile.ZipFile(zip_path) as z:
            assert not any(x.endswith((".paper", ".beam", ".py")) for x in z.namelist())
            assert z.testzip() is None
        with zip_path.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        flags = ["--project", project, "--claude-code", "--claude-desktop", "--codex"]
        installer = [sys.executable, "-IB", "scripts/install.py", "--archive", zip_path, "--sha256", digest]
        subprocess.run([*installer, *flags, "--dry-run"], env=env, check=True, capture_output=True, timeout=15)
        assert not list(home.iterdir()) and not list(project.iterdir())
        subprocess.run([*installer, *flags], env=env, check=True, timeout=60)
        binary, = home.rglob("inkmosphere")
        folder = binary.parent
        assert binary.stat().st_mode & 0o777 == 0o700
        manifest = json.loads((folder / "files.json").read_bytes())
        for entry in manifest["files"]:
            file = folder / entry["name"]
            assert not file.stat().st_mode & 0o077, file
            with file.open("rb") as f:
                assert hashlib.file_digest(f, "sha256").hexdigest() == entry["sha256"]
        plugin = project / ".opencode/plugins/inkmosphere.js"
        assert folder.name in plugin.read_text() and str(home) not in plugin.read_text()
        config = home / ".codex/config.toml"
        settings = tomllib.loads(config.read_text())["mcp_servers"]["inkmosphere"]
        assert settings["command"] == str(binary)
        assert settings["args"] == ["mcp", "--desktop"]
        for path in [home/".claude.json", home/".config/Claude/claude_desktop_config.json"]:
            assert json.loads(path.read_bytes())["mcpServers"]["inkmosphere"]["command"] == str(binary)
        menu = (home / ".local/share/applications/inkmosphere.desktop").read_text()
        assert "10%%" in menu and r'\\$' in menu and r'\\"' in menu
        before = {f: f.stat().st_mtime_ns for f in (plugin, config, binary)}
        subprocess.run([binary, "install", *flags], env=env, check=True, capture_output=True, timeout=60)
        assert before == {f: f.stat().st_mtime_ns for f in before}
        assert not list(home.rglob("*.paper"))
        subprocess.run([binary, "unlink", *flags], env=env, check=True, capture_output=True, timeout=60)
        assert not plugin.exists()
        assert config.read_bytes() == b""
        assert binary.exists()
        assert not (home / ".codex/skills/paper/SKILL.md").exists()
        print("PASS checksum, extraction, package probes, private assets, all links, repeat install and selective unlink")


def upgrade(previous, package):
    """Move only the owned entries, preserving the old app and personal data."""
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        home, project = root/"paper user", root/"my project"
        project.mkdir()
        code = home/".codex"
        code.mkdir(parents=True)
        conf = code/"config.toml"
        original = b'# keep these comments\n[projects."hello"]\ntrust_level = "trusted"\n'
        conf.write_bytes(original)
        data = home/".local/share/digital-paper"
        data.mkdir(parents=True)
        sheet = data/"page.paper"
        untouched = b"private user bytes"
        sheet.write_bytes(untouched)
        env = dict(HOME=str(home), PATH=os.environ["PATH"])
        flags = ["--project", project, "--codex", "--claude-code", "--claude-desktop"]
        link = project/".opencode/plugins/inkmosphere.js"
        claude = [home/".claude.json", home/".config/Claude/claude_desktop_config.json"]

        def install(folder, *extra, expected=True):
            p = subprocess.run([folder/"inkmosphere", "install", *flags, *extra],
                               cwd=project, env=env, capture_output=True, timeout=75)
            assert (p.returncode == 0) == expected, (p.stdout[:400], p.stderr[:400])
            assert sheet.read_bytes() == untouched
            return p

        def installed():
            current = Path(tomllib.loads(conf.read_text())["mcp_servers"]["inkmosphere"]["command"])
            assert current.is_file() and conf.read_bytes().startswith(original)
            assert current.parent.name in link.read_text()
            for path in claude:
                assert json.loads(path.read_bytes())["mcpServers"]["inkmosphere"]["command"] == str(current)
            return current

        install(previous)
        old = installed()
        saved = {f: f.read_bytes() for f in (link, conf, *claude)}
        install(package, "--dry-run")
        assert all(f.read_bytes() == b for f,b in saved.items())
        link.write_bytes(saved[link]+b"// my edit\n")
        install(package, expected=False)
        assert link.read_bytes() == saved[link]+b"// my edit\n"
        assert all(f.read_bytes() == b for f,b in saved.items() if f != link)
        link.write_bytes(saved[link])
        install(package)
        new = installed()
        assert new != old and old.is_file()
        assert (new.parent/"opencode/client.wasm").read_bytes().startswith(b"\0asm")
        install(previous, expected=False)
        assert installed() == new
        print("PASS native upgrade, edited plugin refusal, user files, all clients and downgrade refusal")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    parser.add_argument("--previous", type=Path, help="a trusted earlier native package")
    opts = parser.parse_args()
    check(opts.package.resolve())
    if opts.previous:
        upgrade(opts.previous.resolve(), opts.package.resolve())
