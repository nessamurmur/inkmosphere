"""Prepare or verify a single versioned set of GitHub Release assets locally.

No GitHub write, signing service, upload, or tag is performed here.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import install
VERSION = json.loads((ROOT / "portable/host/version.json").read_bytes())
TAG = "v" + VERSION["version"]
WEB_TARGETS = (*install.TARGETS.values(), "Android", "iOS-Xcode")
TARGETS = WEB_TARGETS + ("Linux-x64-Portable",)
PYTHON = [sys.executable, "-B"]


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def filename(target):
    return f"Inkmosphere-{TAG}-{target}.zip"


def checksums(folder):
    files = sorted(p for p in folder.iterdir() if p.name != "SHA256SUMS")
    return "".join(f"{sha(p)}  {p.name}\n" for p in files)


def verify_desktop(archive):
    for entry in ("inkmosphere", "files.json", "paper/SKILL.md", "paper/agents/openai.yaml", "paper.zip",
                  "native.json", "opencode/client.wasm", "opencode/abi.mjs", "speech/libvosk.so",
                  "THIRD-PARTY.txt", "speech/NOTICE.txt", "speech/model/am/final.mdl"):
        check(archive.getinfo("Inkmosphere/" + entry).file_size, "Incomplete native Linux app")
    check(not any(name.endswith(".paper") for name in archive.namelist()), "Unexpected paper in package")


def check_install(archive):
    with tempfile.TemporaryDirectory(dir=archive.parent.parent) as tmp, archive.open("rb") as stream:
        home = Path(tmp) / "home"
        home.mkdir()
        try:
            app = install.unpack(stream, Path(tmp), "linux/amd64")
        except ValueError as error:
            raise ValueError(f"{archive.name} cannot be installed. {error}") from None
        result = subprocess.run([app, "install", "--dry-run"], capture_output=True, text=True,
                                env=dict(os.environ, HOME=str(home), XDG_DATA_HOME=""))
        check(result.returncode == 0, f"{archive.name} cannot be installed. {result.stderr.strip()}")


def native_zip(checkout, assets, commit):
    archive = assets / filename("Linux-x64")
    with tempfile.TemporaryDirectory(dir=assets.parent) as work:
        app = Path(work) / "Inkmosphere"
        subprocess.run(["bash", "scripts/package-linux.sh", str(app)], cwd=checkout,
                       env=dict(os.environ, PAPER_PYTHON=sys.executable), check=True)
        subprocess.run([app / "inkmosphere", "--check"], check=True)
        check(subprocess.check_output([app / "inkmosphere", "--version"], text=True).strip()
              == f'Inkmosphere {VERSION["version"]}', "Wrong desktop version")
        with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as output:
            output.comment = commit.encode()
            for path in sorted(app.rglob("*")):
                if path.is_file():
                    output.write(path, path.relative_to(work))
    with zipfile.ZipFile(archive) as package:
        check(package.testzip() is None, "Damaged Linux archive")
        verify_desktop(package)
    check_install(archive)
    print(sha(archive), archive.name)


def desktop(folder):
    check(not folder.exists(), "Choose a fresh output folder")
    check(git("status", "--porcelain") == "", "Start at a clean commit")
    commit = git("rev-parse", "--verify", "HEAD")
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        ready = Path(tmp) / "ready"
        ready.mkdir()
        native_zip(ROOT, ready, commit)
        (ready / "SHA256SUMS").write_bytes(checksums(ready).encode())
        ready.rename(folder)


def verify(folder):
    assets = folder / "assets"
    expected = {filename(t) for t in (*TARGETS, "source")} | {"release.json", "SHA256SUMS"}
    check({p.name for p in assets.iterdir()} == expected, "Missing or unexpected release files")
    check(all(p.is_file() and not p.is_symlink() for p in assets.iterdir()), "Expected regular files")
    check((assets / "SHA256SUMS").read_bytes() == checksums(assets).encode(), "Checksum mismatch")
    manifest = json.loads((assets / "release.json").read_bytes())
    commit = manifest["commit"]
    check(re.fullmatch("[0-9a-f]{40}", commit), "Missing source revision")
    check(manifest["tag"] == TAG and manifest["release"] == VERSION, "Unexpected version")
    check(manifest["platforms"] == {t: filename(t) for t in TARGETS}, "Wrong platform map")
    with zipfile.ZipFile(assets / filename("source")) as source:
        check(source.comment == commit.encode(), "Source ZIP belongs to another commit")
        check(source.testzip() is None, "Damaged source")
        root = f"Inkmosphere-{TAG}/"
        version = source.read(root + "portable/host/version.json")
        check(json.loads(version) == VERSION, "Source version mismatch")
        license_text = source.read(root + "LICENSE")
    for target in TARGETS:
        with zipfile.ZipFile(assets / filename(target)) as archive:
            prefix = f"Inkmosphere-{target}/" if target in ("iOS-Xcode", "Android") else "Inkmosphere/"
            check(archive.testzip() is None, f"Damaged {target} archive")
            check(archive.read(prefix + "version.json") == version, f"Wrong version in {target}")
            check(archive.read(prefix + "LICENSE") == license_text, f"Wrong license in {target}")
            if target == "Linux-x64":
                verify_desktop(archive)
    print(f"PASS {TAG} at {commit} · {len(TARGETS)} platform archives, source, manifest and checksums")
    return manifest


def pack(folder):
    manifest = verify(folder)
    assets = folder/"assets"
    prefix = f"Inkmosphere-{TAG}/"
    result = folder/f"Inkmosphere-{TAG}-all-platforms.tar.xz"
    check(not result.exists(), "The offline kit already exists")
    with zipfile.ZipFile(assets/filename("source")) as source:
        files = {name: source.read(prefix+name) for name in (
            "LICENSE", "CHANGELOG.md", "NOTICES.md", "PRIVACY.md", "INSTALL.md", "PLATFORMS.md",
            "portable/START-HERE.md", "portable/PROJECT.md", "portable/VERIFY.md", "docs/OFFLINE.md",
            "scripts/install.py", "portable/host/version.json")}
        pins = {key: hashlib.sha256(files[key]).hexdigest()
                for key in ("scripts/install.py", "portable/host/version.json")}
        pins["assets/SHA256SUMS"] = sha(assets/"SHA256SUMS")
        script = source.read(prefix+"scripts/offline.py")
        check(script.count(b"PINS = None") == 1, "Offline installer template mismatch")
        files["link.py"] = script.replace(b"PINS = None", b"PINS = "+repr(pins).encode())
        files["START.md"] = files["docs/OFFLINE.md"]
        files["REVISION.txt"] = (manifest["tag"]+"  "+manifest["commit"]+"\n").encode()
    with tempfile.TemporaryDirectory(dir=folder) as work:
        staged = Path(work)/result.name
        with tarfile.open(staged, "x:xz", preset=9) as archive:
            def add(name, stream, size):
                info = tarfile.TarInfo(prefix+name)
                info.size = size
                archive.addfile(info, stream)
            for name, data in sorted(files.items()):
                add(name, io.BytesIO(data), len(data))
            for file in sorted(assets.iterdir()):
                with file.open("rb") as stream:
                    add("assets/"+file.name, stream, file.stat().st_size)
        os.link(staged, result)
    print(sha(result), result.name)
    return result


def prepare(folder):
    check(not folder.exists(), "Choose a fresh output directory")
    check(git("status", "--porcelain") == "", "Start at a clean commit")
    commit = git("rev-parse", "--verify", "HEAD")
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="paper-", dir=folder.parent) as tmp:
        base = Path(tmp)
        checkout = base / "tree"
        dist = base / "dist"
        ready = base / "ready"
        assets = ready / "assets"
        assets.mkdir(parents=True)
        tar = base / "input.tar"
        git("archive", "--format=tar", "-o", tar, commit)
        with tarfile.open(tar) as archive:
            archive.extractall(checkout, filter="data")
        git("archive", "--format=zip", f"--prefix=Inkmosphere-{TAG}/",
            "-o", assets / filename("source"), commit)
        env = dict(os.environ, PAPER_DIST=str(dist), PYTHONDONTWRITEBYTECODE="1")

        def run(*cmd):
            subprocess.run(cmd, check=True, cwd=checkout, env=env)

        changelog = (checkout / "CHANGELOG.md").read_text(encoding="utf-8")
        section = "\n## " + VERSION["version"] + "\n"
        check(changelog.count(section) == 1, "Add this version to CHANGELOG.md")
        notes = changelog.split(section)[1].split("\n## ")[0].strip()
        footer = f"\n\nSource commit `{commit}`. Verify each downloaded file against `SHA256SUMS`.\n"
        (ready / "NOTES.md").write_text(notes + footer, encoding="utf-8")
        print(f"Building {TAG} from {commit}", flush=True)
        run(*PYTHON, "scripts/check.py")
        run(*PYTHON, "scripts/test_install.py")
        run(*PYTHON, "scripts/test_offline.py")
        run(*PYTHON, "proofs/opencode/practice.py", "--verify")
        run(*PYTHON, "site/test_build.py")
        run(*PYTHON, "site/build.py", "--source", assets / filename("source"), "--out", base / "site")
        check(sha(base / "site/assets/source.zip") == sha(assets / filename("source")),
              "The site download differs from the release source")
        run("bash", "portable/build.sh", "all")
        run("bash", "portable/android/build.sh", dist / "speech", dist / "android")
        run(*PYTHON, "portable/ios/prepare.py")
        run(*PYTHON, "portable/mobile_package.py", dist, "android", "ios")
        run(*PYTHON, "portable/tests/packages.py", *(dist / f"Inkmosphere-{t}.zip" for t in WEB_TARGETS))
        for target in WEB_TARGETS:
            label = "Linux-x64-Portable" if target == "Linux-x64" else target
            (dist / f"Inkmosphere-{target}.zip").rename(assets / filename(label))
        check_install(assets / filename("Linux-x64-Portable"))
        if Path("/lib/ld-linux.so.2").exists():
            check_install(assets / filename("Linux-x86"))
        native_zip(checkout, assets, commit)
        manifest = dict(tag=TAG, release=VERSION, commit=commit,
                        platforms={t: filename(t) for t in TARGETS})
        (assets / "release.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        (assets / "SHA256SUMS").write_bytes(checksums(assets).encode())
        verify(ready)
        ready.rename(folder)
    print("Local release files in", folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("desktop", "prepare", "verify", "pack"))
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    number = r"(?:0|[1-9][0-9]*)"
    check(re.fullmatch(fr"v{number}\.{number}\.{number}", TAG), "Expected a vMAJOR.MINOR.PATCH release tag")
    check(type(VERSION["build"]) is int and VERSION["build"] > 0, "Invalid build number")
    if args.action == "desktop":
        os.umask(0o077)
        desktop(args.folder.resolve())
    elif args.action == "prepare":
        os.umask(0o077)
        prepare(args.folder.resolve())
    elif args.action == "pack":
        os.umask(0o077)
        pack(args.folder.resolve())
    else:
        verify(args.folder.resolve())
