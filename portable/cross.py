"""Build a launcher with Blood, Clang and the target libraries in Zig.

Use the compiler's target-specific IR and machine flags. No target SDK is
needed on the release builder. The Mach-O image must include its resources
before the linker signs it, so use a read-only section there.
"""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory

import abi32
import embed

ROOT = Path(__file__).resolve().parents[1]
PROFILES = {
    "linux/amd64": ("linux-x64", "x86_64-linux-gnu.2.34"),
    "linux/arm64": ("linux-arm64", "aarch64-linux-gnu.2.34"),
    "windows/amd64": ("windows-x64", "x86_64-windows-gnu"),
    "windows/arm64": ("windows-arm64", "aarch64-windows-gnu"),
    "darwin/arm64": ("macos-arm64", "aarch64-macos.15.0"),
}


def run(*args, cwd=ROOT, env=None):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def machine_flags(directory, target):
    manifest = (directory / "MANIFEST.txt").read_text().splitlines()
    flags = shlex.split(next(line for line in manifest if line.startswith("cflags: "))[8:])
    if target.startswith("windows/"):
        # The Windows Blood profile normally links against the MSVC CRT.
        # Select MinGW consistently for both the objects and the link.
        cpu = PROFILES[target][1].split("-")[0]
        flags = [flag for flag in flags if not flag.startswith(("-fms-runtime-lib=", "--target="))]
        flags.append("--target=" + cpu + "-w64-windows-gnu")
    return ["-O2" if flag == "-O3" else flag for flag in flags]


def objects(directory, flags, workers):
    def compile_one(source):
        result = source.with_suffix(".o")
        run("clang", *flags, "-c", source.name, "-o", result.name, cwd=directory)
        return result.name

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(compile_one, sorted(directory.glob("*.ll"))))


def build(target, binary):
    workers = max(1, int(os.environ.get("PAPER_JOBS", min(os.cpu_count() or 1, 4))))
    small = target in abi32.PROFILES
    profile, triple = abi32.PROFILES[target][:2] if small else PROFILES[target]
    system = target.split("/")[0]
    with TemporaryDirectory(dir=binary.parent, prefix="blood.") as temp:
        folder = Path(temp) / "ir"
        # Blood's defaults require x86-64-v3 or newer ARM instructions
        # such as LSE. Set the CPU when generating the IR so it applies
        # to runtime code, functions and the manifest's compiler flags.
        # Apple and the 32-bit emitters have their own target profiles.
        env = None
        if not small and system in ("linux", "windows"):
            env = dict(os.environ, BLOOD_CPU="generic")
        run("blood", "build", "--emit", "ir", "--target", profile, "host.main", "-o", folder, env=env)
        if small:
            units = abi32.objects(folder, target, workers)
        else:
            units = objects(folder, machine_flags(folder, target), workers)
        program = folder / ("launcher.exe" if system == "windows" else "launcher")
        if system == "darwin":
            (folder / "contents").write_bytes(embed.pack(target))
            (folder / "resources.s").write_text(
                '.section __DATA_CONST,__ink,regular,no_dead_strip\n.incbin "contents"\n'
            )
            run(
                "clang",
                "--target=arm64-apple-macosx15.0",
                "-c",
                "resources.s",
                "-o",
                "resources.o",
                cwd=folder,
            )
            units.append("resources.o")
        elif system == "windows":
            units.extend(
                [
                    "blood0.res",
                    "-lkernel32",
                    "-lapi-ms-win-core-synch-l1-2-0",
                    "-lbcrypt",
                    "-lws2_32",
                    "-Wl,--stack,8388608",
                ]
            )
        else:
            units.extend(["-lm", "-lpthread", "-ldl", "-Wl,-z,relro,-z,now", "-pie"])
        run("zig", "cc", "-target", triple, "-O2", "-s", "-o", program.name, *units, cwd=folder)
        if system == "darwin":
            program.chmod(0o755)
            program.replace(binary)
        else:
            embed.assemble(program, target, binary)
