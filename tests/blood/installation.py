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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    check(parser.parse_args().package.resolve())
