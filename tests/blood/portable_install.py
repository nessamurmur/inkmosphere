"""Install and unlink a real distribution under an isolated temporary HOME."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

PLUGIN = Path(".opencode/plugins/inkmosphere.js")


def test(source, legacy):
    binary = source / "inkmosphere"
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        home = root / "new user"
        project = home / "work #1"
        project.mkdir(parents=True)
        config = project / "opencode.jsonc"
        comments = b"// Preserve comments and trailing commas.\n{\"plugins\": [\"example\"],}\n"
        versions = home / ".inkmosphere/versions"
        link = project / PLUGIN
        env = dict(PATH=os.environ["PATH"], HOME=str(home), XDG_CONFIG_HOME=str(home / "config"))

        def invoke(action="install", *args, program=binary, ok=True, location=project):
            call = [program, action, "--project", location, *args]
            result = subprocess.run(call, env=env, cwd=project, capture_output=True, text=True, timeout=25)
            assert (result.returncode == 0) == ok, (call, result.stdout, result.stderr)
            return result.stdout

        for dest in (home, root / "nonexistent", "/"):
            invoke(location=dest, ok=False)
        for content in [
            '{"mcp":{"Inkmosphere":{"enabled":false}}}',
            '{"plugins":["/opt/Inkmosphere/opencode"]}',
            '{"plugins":[{"package":"@team/inkmosphere@2"}]}',
            r'{"plugins":["C:\\Apps\\Inkmosphere\\opencode\\"]}',
            '{"plugins":["file:///usr/share/.inkmosphere/versions/v1/opencode"]}',
            '{"plugins":["%69nkmosphere"]}',
            '{"plugins":["inkmosphere"], // preserve\n}',
        ]:
            config.write_text(content)
            invoke(ok=False)
            assert config.read_text() == content
        for content in [
            '{"plugins":["/work/inkmosphere/source/proofs/terminal"]}',
            '{"plugins":[{"package":"./charts"}],"name":"Inkmosphere trial"}',
            '{"mcp":{"other":{"enabled":false}}}',
        ]:
            config.write_text(content)
            assert "Would link" in invoke("install", "--dry-run")
            assert config.read_text() == content
        config.write_bytes(comments)
        assert not versions.exists() and not (project / ".opencode").exists()
        (project / ".opencode").symlink_to(root, target_is_directory=True)
        invoke(ok=False)
        (project / ".opencode").unlink()
        link.parent.mkdir(parents=True)
        link.with_suffix(".ts").touch()
        invoke(ok=False)
        link.with_suffix(".ts").unlink()
        assert not versions.exists()
        print("PASS dry runs, configuration collisions, encoded paths, unrelated plugins and directory redirects")

        stage = root / "copy"
        shutil.copytree(source, stage)
        (stage / "do-not-copy.paper").write_text("foreign")
        client = stage / "opencode/client.wasm"
        data = client.read_bytes()
        client.write_bytes(data + b"changed")
        invoke(program=stage / binary.name, ok=False)
        client.unlink()
        client.symlink_to(source / "opencode/client.wasm")
        invoke(program=stage / binary.name, ok=False)
        client.unlink()
        client.write_bytes(data)
        assert not versions.exists() and not link.exists()
        assert "Verified the package" in invoke(program=stage / binary.name)
        installed, = versions.iterdir()
        with binary.open("rb") as stream:
            prefix = hashlib.file_digest(stream, "sha256").hexdigest()[:16]
        assert installed.name.endswith("-linux-amd64-" + prefix)
        assert not (installed / "do-not-copy.paper").exists()
        for item in installed.rglob("*"):
            if item.is_file():
                assert item.read_bytes() == (source / item.relative_to(installed)).read_bytes()
                assert item.stat().st_mode & 0o077 == 0
        assert os.access(installed / "open-example.sh", os.X_OK)
        assert config.read_bytes() == comments and installed.name in link.read_text() and str(home) not in link.read_text()
        original = link.read_bytes()
        invoke(location=".")
        assert link.read_bytes() == original
        altered = original + b"// local edits\n"
        link.write_bytes(altered)
        invoke(ok=False)
        invoke("unlink", ok=False)
        assert altered == link.read_bytes()
        link.write_bytes(original)
        assert "Would unlink" in invoke("unlink", "--dry-run")
        assert original == link.read_bytes()
        invoke("unlink", program=installed / "inkmosphere")
        invoke("unlink")
        assert not link.exists()
        (installed / "opencode/index.js").write_text("old settings")
        invoke(ok=False)
        assert (installed / "opencode/index.js").read_text() == "old settings"
        assert not link.exists() and config.read_bytes() == comments
        print("PASS exact package inventory, private file modes, matching link only, idempotence and no overwritten settings")

        if not legacy:
            return
        home = root / "previous"
        home.mkdir()
        env.update(HOME=str(home), XDG_CONFIG_HOME=str(home / "config"))
        current = home / ".inkmosphere/versions"
        invoke(program=legacy / "inkmosphere")
        old, = current.iterdir()
        previous = link.read_bytes()
        assert old.name.encode() in previous
        assert "Would upgrade" in invoke("install", "--dry-run")
        assert list(current.iterdir()) == [old] and link.read_bytes() == previous
        old_client = old / "opencode/connected.mjs"
        prior = old_client.read_bytes()
        old_client.write_bytes(prior+b"// changed")
        invoke(ok=False)
        assert link.read_bytes() == previous
        old_client.write_bytes(prior)
        assert "Upgraded" in invoke()
        updated = link.read_bytes()
        assert updated != previous
        invoke("unlink", program=legacy / "inkmosphere", ok=False)
        assert link.read_bytes() == updated and old_client.read_bytes() == prior
        print("PASS one-way migration from the 0.5.1 portable launcher requires the matching original client")


if __name__ == "__main__":
    test(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None)
