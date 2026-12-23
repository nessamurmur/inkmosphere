"""Run real Linux release programs under qemu-user.

Provide the matching dynamic loader and glibc in --sysroot. Extra arguments
after -- are passed to the Chromium test. The wrapper runs the real ELF from
the extracted archive, so its resource lookup and MCP child both get tested.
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
TARGETS = {"Linux-x86": "qemu-i386", "Linux-ARM64": "qemu-aarch64", "Linux-ARMv7": "qemu-arm"}


def run(args, desktop):
    emulator = next((value for key, value in TARGETS.items() if args.package.stem.endswith(key)), None)
    if not emulator or not shutil.which(emulator):
        raise SystemExit(f"Provide a supported Linux archive and its qemu-user emulator {emulator}")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "Inkmosphere"
        with zipfile.ZipFile(args.package) as archive:
            archive.extractall(tmp)
        wrapper = folder/"inkmosphere"
        binary = wrapper.rename(folder/"launcher")
        binary.chmod(0o700)
        command = shlex.join([emulator, "-L", str(args.sysroot.resolve()), str(binary)])
        wrapper.write_text(f'#!/bin/sh\nulimit -c 0\nexec {command} "$@"\n')
        wrapper.chmod(0o700)
        subprocess.run([sys.executable, "-IB", HERE/"portable.py", wrapper], check=True)
        if args.desktop:
            subprocess.run([sys.executable, "-B", ROOT/"portable/tests/desktop.py",
                            wrapper, args.desktop, *desktop], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    parser.add_argument("--sysroot", required=True, type=Path)
    parser.add_argument("--desktop", type=Path, help="Output directory for optional Chromium run")
    args, desktop = parser.parse_known_args()
    if desktop and (not args.desktop or desktop[0] != "--"):
        parser.error("Use --desktop DIR -- ARGS for browser testing")
    run(args, desktop[1:])
