"""Exercise the release packer with small local fixtures. No real installation."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release  # noqa: E402


def fake_release(folder):
    assets = folder/"assets"
    assets.mkdir()
    commit = "a"*40
    prefix = f"Inkmosphere-{release.TAG}/"
    with zipfile.ZipFile(assets/release.filename("source"), "x") as source:
        source.comment = commit.encode()
        for name in ("scripts/offline.py", "scripts/install.py", "LICENSE", "CHANGELOG.md", "INSTALL.md",
                     "NOTICES.md", "PRIVACY.md", "PLATFORMS.md", "portable/PROJECT.md", "portable/VERIFY.md",
                     "portable/START-HERE.md", "docs/OFFLINE.md", "portable/host/version.json"):
            source.write(release.ROOT/name, prefix+name)
    platforms = {target:release.filename(target) for target in release.TARGETS}
    for target, name in platforms.items():
        prefix = f"Inkmosphere-{target}/" if target in ("Android","iOS-Xcode") else "Inkmosphere/"
        with zipfile.ZipFile(assets/name, "x") as archive:
            archive.write(release.ROOT/"portable/host/version.json",prefix+"version.json")
            archive.write(release.ROOT/"LICENSE",prefix+"LICENSE")
            if target == "Linux-x64":
                for item in ("inkmosphere", "files.json", "paper/SKILL.md", "paper/agents/openai.yaml", "paper.zip",
                             "native.json", "opencode/client.wasm", "opencode/abi.mjs", "speech/libvosk.so",
                             "THIRD-PARTY.txt", "speech/NOTICE.txt", "speech/model/am/final.mdl"):
                    archive.writestr(prefix + item, "fixture")
    (assets/"release.json").write_text(json.dumps(dict(commit=commit,tag=release.TAG,
                                                     platforms=platforms,release=release.VERSION)))
    (assets/"SHA256SUMS").write_bytes(release.checksums(assets).encode())


class OfflineKit(unittest.TestCase):
    def test_offline_packet(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            folder = Path(tmp)
            fake_release(folder)
            (folder/"private.paper").write_bytes(b"not for distribution")
            output = release.pack(folder)
            with self.assertRaises(ValueError):
                release.pack(folder)
            with tarfile.open(output) as archive:
                self.assertTrue(all(file.isreg() for file in archive))
                archive.extractall(folder/"copy",filter="data")
            kit = folder/"copy"/f"Inkmosphere-{release.TAG}"
            self.assertFalse(list(kit.rglob("*.paper")))
            self.assertEqual((kit/"START.md").read_bytes(), (kit/"docs/OFFLINE.md").read_bytes())
            self.assertEqual((kit/"scripts/install.py").read_bytes(),(release.ROOT/"scripts/install.py").read_bytes())
            project = folder/"example project #2"
            project.mkdir()

            def run(*args, ok=True):
                result = subprocess.run([sys.executable, "-IB", str(kit/"link.py"), *args],
                                        cwd=project, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode == 0,ok,result.stderr[:140])
                self.assertFalse(list(project.iterdir()))
                return result

            self.assertIn("14 release files",run("--verify").stdout)
            self.assertIn("Linux-x64-Portable", release.TARGETS)
            self.assertIn("Use the specified release ZIP",run("--project",str(project),"--dry-run").stdout)
            run(ok=False)
            run("--project",str(folder/"missing"),"--dry-run",ok=False)
            for name in ("scripts/install.py","portable/host/version.json","assets/SHA256SUMS",
                         "assets/release.json","assets/"+release.filename("Linux-x64")):
                path = kit/name
                original = path.read_bytes()
                path.write_bytes(original+b"changed")
                self.assertIn("verification failed", run("--project",str(project),"--dry-run",ok=False).stderr)
                path.write_bytes(original)
            (kit/"assets"/"extra").write_text("unexpected")
            self.assertIn("file list",run("--verify",ok=False).stderr)


if __name__ == "__main__":
    unittest.main()
