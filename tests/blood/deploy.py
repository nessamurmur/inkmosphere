"""Exercise a real portable installer in an isolated profile, including on Windows."""

import os
import subprocess
import sys
from pathlib import Path
import tempfile

EXE = (
    "inkmosphere.exe"
    if os.name == "nt"
    else "Inkmosphere.app/Contents/MacOS/inkmosphere"
    if sys.platform == "darwin"
    else "inkmosphere"
)


def test(source):
    with tempfile.TemporaryDirectory() as scratch:
        home = Path(scratch) / "Test user"
        project = home / "Résumé #2"
        project.mkdir(parents=True)
        link = project / ".opencode/plugins/inkmosphere.js"
        versions = home / ".inkmosphere/versions"
        env = dict(
            os.environ,
            HOME=str(home),
            USERPROFILE=str(home),
            APPDATA=str(home / "AppData"),
            XDG_CONFIG_HOME=str(home / ".config"),
        )
        exe = source / EXE

        def run(*args, binary=exe):
            result = subprocess.run(
                [binary, *args, "--project", project], cwd=home, env=env, timeout=180, capture_output=True
            )
            assert result.returncode == 0, (args, result.returncode, result.stdout, result.stderr)
            return result.stdout

        assert b"Would link" in run("install", "--dry-run")
        assert not link.exists() and not versions.exists()
        print("PASS preview made no changes", flush=True)
        assert b"Verified the package" in run("install")
        (installed,) = versions.iterdir()
        settings = link.read_bytes()
        assert installed.name.encode() in settings
        assert (installed / EXE).read_bytes() == exe.read_bytes()
        for name in [
            "opencode/index.js",
            "opencode/connected.mjs",
            "opencode/client.wasm",
            "opencode/abi.mjs",
        ]:
            assert (installed / name).read_bytes() == (source / name).read_bytes()
        assert b"Would unlink" in run("unlink", "--dry-run", binary=installed / EXE)
        assert link.read_bytes() == settings
        assert b"Unlinked" in run("unlink", binary=installed / EXE)
        assert not link.exists() and installed.is_dir()
        print("PASS installed MCP, version-pinned client and reversible project link", flush=True)


if __name__ == "__main__":
    test(Path(sys.argv[1]).resolve())
