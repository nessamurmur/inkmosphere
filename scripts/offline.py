"""Verify an extracted Inkmosphere kit and optionally link one desktop project."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import runpy
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
# The packer supplies SHA-256 digests from this exact release.
PINS = None


def require(ok, name):
    if not ok:
        raise ValueError(f"Kit verification failed for {name}. Use a fresh, trusted copy.")


def verify_file(file, expected):
    require(file.is_file() and file.resolve() == file, file.name)
    with file.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == expected, file.name)


def verify(root, pins):
    if not pins:
        raise ValueError("Use link.py in the extracted kit or scripts/install.py in a checkout.")
    for name, digest in pins.items():
        verify_file(root/name, digest)
    assets = root/"assets"
    files = {}
    for line in (assets/"SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ")
        require(name not in files and name == Path(name).name and name not in ("",".",".."), name)
        verify_file(assets/name, digest)
        files[name] = digest
    require({p.name for p in assets.iterdir()} == set(files) | {"SHA256SUMS"}, "file list")
    require("release.json" in files, "release.json")
    data = json.loads((assets/"release.json").read_bytes())
    version = json.loads((root/"portable/host/version.json").read_bytes())
    require(data["release"] == version and data["tag"] == "v"+version["version"], "version")
    require(set(data["platforms"].values()) <= set(files), "platform map")
    print("Verified", data["tag"], data["commit"], "and", len(files)+1, "release files.", flush=True)
    return data["platforms"], files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--verify", action="store_true", help="check the kit only")
    group.add_argument("--project", type=Path, help="link this existing OpenCode project")
    parser.add_argument("--dry-run", action="store_true", help="check the files and show the target only")
    opts = parser.parse_args()
    if sys.version_info < (3, 12):
        parser.error("Use Python 3.12 or run the native installer from the matching ZIP.")
    targets, files = verify(ROOT, PINS)
    if opts.verify:
        return
    # Only the release's verified installer handles CPU selection, extraction
    # and linking. Never import code from a user's project or build from here.
    installer = runpy.run_path(str(ROOT/"scripts/install.py"))
    _, label = installer["platform_target"](platform.system(), platform.machine())
    name = targets[label]
    opts.archive = ROOT/"assets"/name
    opts.sha256 = files[name]
    installer["install"](opts)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        sys.exit(str(exc))
