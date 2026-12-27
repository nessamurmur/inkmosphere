from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shlex
import shutil
import subprocess

from .lower import expect, lower

HERE = Path(__file__).resolve().parent
PROFILES = {
    "linux/386": ("linux-x64", "x86-linux-gnu.2.34", "i686-unknown-linux-gnu", "pentium4", "+sse2"),
    "linux/arm": (
        "linux-x64",
        "arm-linux-gnueabihf.2.34",
        "armv7-unknown-linux-gnueabihf",
        "cortex-a7",
        "+vfp3,+neon",
    ),
    "windows/386": ("windows-x64", "x86-windows-gnu", "i686-w64-windows-gnu", "pentium4", "+sse2"),
}


def emitter(folder):
    config = os.environ.get("LLVM_CONFIG") or shutil.which("llvm-config-19") or "llvm-config"

    def flags(*args):
        return shlex.split(subprocess.check_output([config, *args], text=True))

    if flags("--version")[0].split(".")[0] != "19":
        raise ValueError("Use the LLVM 19 development package for 32-bit builds.")
    output = folder / "emit"
    subprocess.run(
        [
            os.environ.get("CXX", "c++"),
            *flags("--cxxflags"),
            "-std=c++17",
            "-O1",
            HERE / "emit.cc",
            *flags("--link-shared", "--ldflags", "--libs"),
            "-o",
            output,
        ],
        check=True,
    )
    return output


def objects(folder, target, workers):
    _, _, triple, cpu, features = PROFILES[target]
    codegen = emitter(folder)
    windows = target.startswith("windows/")
    sources = sorted(folder.glob("*.ll"))
    modules = [source.read_text(encoding="utf-8") for source in sources]
    expect(modules, windows)

    def compile_one(source, module):
        ir = source.with_suffix(".32.ll")
        obj = source.with_suffix(".o")
        ir.write_text(lower(module, windows), encoding="utf-8")
        subprocess.run([codegen, triple, cpu, features, ir, obj], check=True)
        return obj.name

    with ThreadPoolExecutor(max_workers=workers) as pool:
        units = list(pool.map(compile_one, sources, modules))
    units.extend(
        [
            "-ffunction-sections",
            "-fno-strict-aliasing",
            "-Werror",
            HERE / ("windows.c" if windows else "linux.c"),
        ]
    )
    if windows:
        units.append("-lntdll")
    else:
        units.extend(["-fPIC", "-Wl,--gc-sections"])
    return units
