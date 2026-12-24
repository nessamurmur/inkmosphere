"""Run real Linux release programs under qemu-user.

Provide the matching dynamic loader and glibc in --sysroot. Use --cpu to
exercise a specific processor instead of QEMU's default. Extra arguments
after -- are passed to the portable Chromium test. The wrapper runs the
real ELF from the extracted archive, including its resource lookup and MCP.
"""
import argparse
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TARGETS = {
    "Linux-x64": "qemu-x86_64",
    "Linux-x64-Portable": "qemu-x86_64",
    "Linux-x86": "qemu-i386",
    "Linux-ARM64": "qemu-aarch64",
    "Linux-ARMv7": "qemu-arm",
}


def run(args, desktop):
    emulator = next((value for key, value in TARGETS.items() if args.package.stem.endswith(key)), None)
    if not emulator or not shutil.which(emulator):
        raise SystemExit(f"Provide a supported Linux archive and its qemu-user emulator {emulator}")
    print("Testing", args.package.name, "with", emulator, args.cpu or "default CPU", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "Inkmosphere"
        with zipfile.ZipFile(args.package) as archive:
            archive.extractall(tmp)
        wrapper = folder/"inkmosphere"
        binary = wrapper.rename(folder/"launcher")
        binary.chmod(0o700)
        processor = ["-cpu", args.cpu] if args.cpu else []
        command = shlex.join([emulator, *processor, "-L", str(args.sysroot.resolve()), str(binary)])
        wrapper.write_text(f'#!/bin/sh\nulimit -c 0\nexec {command} "$@"\n')
        wrapper.chmod(0o700)
        subprocess.run([wrapper, "--version"], check=True, timeout=30)
        if (folder / "native.json").is_file():
            if args.desktop:
                raise SystemExit("--desktop is for the portable Chromium editor")
            subprocess.run([wrapper, "--check"], check=True, timeout=60)
            for suite in ("mcp", "desktop", "journal"):
                subprocess.run([sys.executable, "-B", HERE / f"{suite}.py", wrapper], check=True)
            return
        subprocess.run([sys.executable, "-IB", HERE/"portable.py", wrapper], check=True)
        if args.desktop:
            subprocess.run([sys.executable, "-B", ROOT/"portable/tests/desktop.py",
                            wrapper, args.desktop, *desktop], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    parser.add_argument("--sysroot", required=True, type=Path)
    parser.add_argument("--cpu", help="Processor model from the emulator's -cpu help list")
    parser.add_argument("--desktop", type=Path, help="Output directory for optional Chromium run")
    args, desktop = parser.parse_known_args()
    if desktop and (not args.desktop or desktop[0] != "--"):
        parser.error("Use --desktop DIR -- ARGS for browser testing")
    run(args, desktop[1:])
