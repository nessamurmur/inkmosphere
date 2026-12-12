"""Build the trusted checkout on Linux or use a verified desktop archive."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
RELEASE = json.loads((ROOT / "portable/host/version.json").read_bytes())


def platform_target(system, machine):
    cpu = {
        "amd64": "amd64", "x86_64": "amd64", "arm64": "arm64", "aarch64": "arm64",
        "x86": "386", "i386": "386", "i586": "386", "i686": "386", "armv7l": "arm",
    }.get(machine.lower())
    os_name = {"Linux": "linux", "Windows": "windows", "Darwin": "darwin"}.get(system)
    allowed = {"linux": ("amd64", "arm64", "386", "arm"),
               "windows": ("amd64", "arm64", "386"), "darwin": ("arm64",)}
    if cpu not in allowed.get(os_name, ()):
        raise ValueError(f"No supported desktop package for {system} {machine}. See PLATFORMS.md.")
    label = {"amd64": "x64", "arm64": "ARM64", "386": "x86", "arm": "ARMv7"}[cpu]
    name = "macOS" if system == "Darwin" else system
    return os_name + "/" + cpu, f"{name}-{label}"


def launcher(target):
    system = target.split("/")[0]
    return {"windows": "inkmosphere.exe", "darwin": "Inkmosphere.app/Contents/MacOS/inkmosphere",
            "linux": "inkmosphere"}[system]


def unpack(stream, folder, target):
    """Use an empty private directory. Never extract links or special paths."""
    with zipfile.ZipFile(stream) as archive:
        members = archive.infolist()
        if len(members) > 256 or sum(p.file_size for p in members) > 256 * 1024 * 1024:
            raise ValueError("Unexpected archive size")
        paths = set()
        for p in members:
            parts = p.orig_filename.split("/")
            if (parts[0] != "Inkmosphere" or len(parts) < 2 or
                    any(not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_. -]*", part)
                        or part.endswith((".", " ")) or
                        part.split(".")[0].upper() in ("NUL", "CON", "AUX", "PRN")
                        or re.fullmatch(r"(?:COM|LPT)[0-9]", part.split(".")[0].upper())
                        for part in parts) or
                    not stat.S_ISREG(p.external_attr >> 16) or p.filename.casefold() in paths):
                raise ValueError("Unexpected entry in desktop archive")
            paths.add(p.filename.casefold())
        root = folder / "Inkmosphere"
        exe = launcher(target)
        if ("Inkmosphere/" + exe not in archive.namelist() or
                json.loads(archive.read("Inkmosphere/version.json")) != RELEASE):
            raise ValueError("Use the matching package for this checkout and operating system")
        root.mkdir(mode=0o700)
        for p in members:
            path = folder / p.filename
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(p) as src, path.open("xb") as out:
                shutil.copyfileobj(src, out)
        (root / exe).chmod(0o700)
        return root / exe


def install(opts):
    target, label = platform_target(platform.system(), platform.machine())
    if opts.project and not opts.project.is_dir():
        raise ValueError("Give --project an existing project directory")
    args = ["install"]
    if opts.project:
        args.extend(["--project", str(opts.project.resolve())])
    if opts.archive:
        if not re.fullmatch("[a-fA-F0-9]{64}", opts.sha256 or ""):
            raise ValueError("Supply --sha256 from the trusted release checksums with --archive")
    elif opts.sha256:
        raise ValueError("Use --sha256 only with --archive")
    elif platform.system() != "Linux":
        raise ValueError(f"Use the extracted {label} launcher or give --archive and --sha256")
    else:
        missing = [name for name in ("bash", "cargo", "rustc", "go", "python3") if not shutil.which(name)]
        if missing:
            raise ValueError("Build tools missing: " + ", ".join(missing) + ". See INSTALL.md.")
    print(f"Inkmosphere {RELEASE['version']} · {label}", flush=True)
    if opts.dry_run:
        print("Use the specified release ZIP." if opts.archive else "Build this checkout with portable/build.sh.")
        print("Install in ~/.inkmosphere/versions and check the sample and MCP tools.")
        if opts.project:
            print("Link", opts.project.resolve() / ".opencode/plugins/inkmosphere.js")
        return
    with tempfile.TemporaryDirectory(prefix="inkmosphere-") as tmp:
        folder = Path(tmp)
        path = opts.archive
        if path is None:
            env = dict(os.environ, PAPER_DIST=str(folder / "dist"))
            subprocess.run(["bash", "portable/build.sh", target], check=True, cwd=ROOT, env=env)
            path = folder / "dist" / f"Inkmosphere-{label}.zip"
        with path.open("rb") as stream:
            if opts.archive:
                if hashlib.file_digest(stream, "sha256").hexdigest() != opts.sha256.lower():
                    raise ValueError("Archive does not match the release checksum. Nothing was installed.")
                stream.seek(0)
            binary = unpack(stream, folder, target)
        subprocess.run([str(binary), *args], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, help="link only this OpenCode project")
    parser.add_argument("--archive", type=Path, help="use a trusted release ZIP instead of building")
    parser.add_argument("--sha256", help="expected hash from that release's SHA256SUMS")
    parser.add_argument("--dry-run", action="store_true", help="print the plan without building or writing")
    try:
        install(parser.parse_args())
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as exc:
        sys.exit(str(exc))
