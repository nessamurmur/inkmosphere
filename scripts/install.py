"""Install from a desktop source checkout or a verified desktop archive."""

import argparse
from contextlib import ExitStack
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
DESKTOP_CLIENTS = {
    "--codex": "ChatGPT Desktop and Codex CLI with the paper skill",
    "--claude-code": "Claude Code with the /paper skill",
    "--claude-desktop": "Claude Desktop with the open_paper tool",
}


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
        # A native package ships each Gleam and OTP module as a separate .beam.
        if len(members) > 512 or sum(p.file_size for p in members) > 256 * 1024 * 1024:
            raise ValueError("Unexpected archive size")
        paths = set()
        for p in members:
            parts = p.orig_filename.split("/")
            if (parts[0] != "Inkmosphere" or len(parts) < 2 or
                    any(not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_@. -]*", part)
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
    args = ["--project", str(opts.project.resolve())] if opts.project else []
    clients = [flag for flag in DESKTOP_CLIENTS if getattr(opts, flag[2:].replace("-", "_"), False)]
    with ExitStack() as stack:
        if opts.archive:
            if not re.fullmatch("[a-fA-F0-9]{64}", opts.sha256 or ""):
                raise ValueError("Supply --sha256 from the trusted release checksums with --archive")
            stream = stack.enter_context(opts.archive.open("rb"))
            if hashlib.file_digest(stream, "sha256").hexdigest() != opts.sha256.lower():
                raise ValueError("Archive does not match the release checksum. Nothing was installed.")
            with zipfile.ZipFile(stream) as archive:
                native = {"Inkmosphere/install.py", "Inkmosphere/runtime/sheet.sh"}.issubset(archive.namelist())
                if native and target != "linux/amd64":
                    raise ValueError("Use the native desktop archive on Linux x64.")
        else:
            if opts.sha256:
                raise ValueError("Use --sha256 only with --archive")
            native = target == "linux/amd64" and not opts.portable
        if clients and not native:
            raise ValueError(f"{clients[0]} requires the native Linux x64 app.")
        args.extend(clients)
        if not opts.archive:
            tools = ("cargo", "rustc", "gleam", "erl", "erlc", "bash") if native else ("cargo", "rustc", "go", "esbuild")
            missing = [name for name in tools if not shutil.which(name)]
            if missing:
                raise ValueError("Build tools missing: " + ", ".join(missing) + ". See INSTALL.md or use a release ZIP.")
        edition = "native" if native else "portable"
        print(f"Inkmosphere {RELEASE['version']} · {label} · {edition}", flush=True)
        if opts.dry_run:
            if opts.archive:
                print("Use the specified release ZIP.")
            else:
                print("Build the native Rust and Gleam app." if native else "Build this checkout with portable/build.py.")
            print("Install in ~/.inkmosphere/versions and check the local MCP tools.")
            if native:
                print("Check the Gleam worker and add Inkmosphere to the applications menu.")
            for flag in clients:
                print(f"Link {DESKTOP_CLIENTS[flag]} ({flag}).")
            if opts.project:
                print("Link", opts.project.resolve() / ".opencode/plugins/inkmosphere.js")
            return
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="inkmosphere-")))
        if opts.archive:
            binary = unpack(stream, folder, target)
        elif native:
            binary = folder / "Inkmosphere/inkmosphere"
            subprocess.run(["bash", "scripts/package-linux.sh", str(binary.parent)], check=True,
                           cwd=ROOT, env=dict(os.environ, PAPER_PYTHON=sys.executable))
        else:
            env = dict(os.environ, PAPER_DIST=str(folder / "dist"))
            subprocess.run([sys.executable, "-IB", "-X", "utf8", "portable/build.py", target],
                           check=True, cwd=ROOT, env=env)
            path = folder / "dist" / f"Inkmosphere-{label}.zip"
            with path.open("rb") as stream:
                binary = unpack(stream, folder, target)
        command = [sys.executable, "-IB", str(binary.parent / "install.py")] if native else [str(binary), "install"]
        subprocess.run([*command, *args], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, help="link only this OpenCode project")
    for flag, client in DESKTOP_CLIENTS.items():
        parser.add_argument(flag, action="store_true", help=f"link {client} on Linux x64")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--archive", type=Path, help="use a trusted release ZIP instead of building")
    source.add_argument("--portable", action="store_true", help="build the browser edition on Linux x64")
    parser.add_argument("--sha256", help="expected hash from that release's SHA256SUMS")
    parser.add_argument("--dry-run", action="store_true", help="print the plan without building or writing")
    try:
        install(parser.parse_args())
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as exc:
        sys.exit(str(exc))
