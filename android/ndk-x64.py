#!/usr/bin/env python3
import os
from pathlib import Path
import subprocess
import sys

cc = os.environ["PAPER_ANDROID_CLANG"]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "portable"))
from abi32.lower import plain, refuse

args = [a for a in sys.argv[1:] if not a.startswith(("--target=", "-march=", "-mtls-dialect="))
        and a != "-Wl,-z,pack-relative-relocs"]
if args == ["--version"]:
    subprocess.run([cc, "--version"], check=True)
    print("Inkmosphere Android x86-64 adapter 2")
elif "-c" in args:
    source = Path(args[-1])
    if source.suffix != ".ll" or args[-2] != "--":
        raise SystemExit("Expected Blood LLVM modules from 0.0.20")
    try:
        data = plain(source.read_text()).replace("@__errno_location(", "@__errno(")
        refuse(data, "@__errno_location")
    except ValueError as error:
        raise SystemExit(str(error))
    subprocess.run([cc, *args[:-2], "-x", "ir", "-"], input=data.encode(), check=True)
else:
    os.execv(cc, [cc, *args, "-ldl", "-Wl,-z,max-page-size=16384", "-Wl,-soname,libinkmosphere_android.so"])
