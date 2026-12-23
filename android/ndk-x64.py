#!/usr/bin/env python3
"""Clang driver for the x86_64 Android emulator on Blood 0.0.20.

The compiler supplies an Android profile for ARM64. The emulator uses the
Linux x64 data layout (including struct stat), with Android's C runtime,
target CPU floor, errno accessor and linker instead.
"""
import os
from pathlib import Path
import subprocess
import sys

cc = os.environ["PAPER_ANDROID_CLANG"]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "portable"))
from abi32.lower import plain

args = [a for a in sys.argv[1:] if not a.startswith(("--target=", "-march=", "-mtls-dialect="))
        and a != "-Wl,-z,pack-relative-relocs"]
if args == ["--version"]:
    subprocess.run([cc, "--version"], check=True)
    print("Inkmosphere Android x86-64 adapter 2")
elif "-c" in args:
    source = Path(args[-1])
    if source.suffix != ".ll" or args[-2] != "--":
        raise SystemExit("Expected Blood LLVM modules from 0.0.20")
    # Use portable vector shuffles and scalar fallbacks on emulated CPUs.
    # No address-width translation is required on this LP64 target.
    data = plain(source.read_text()).replace("@__errno_location(", "@__errno(")
    subprocess.run([cc, *args[:-2], "-x", "ir", "-"], input=data.encode(), check=True)
else:
    os.execv(cc, [cc, *args, "-ldl", "-Wl,-z,max-page-size=16384", "-Wl,-soname,libinkmosphere_android.so"])
