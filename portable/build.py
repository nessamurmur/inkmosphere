"""Build the portable paper and desktop packages without a platform shell."""

import os
from pathlib import Path
import subprocess
import sys
import platform

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))
import cross
from install import platform_target
WASM = "wasm32-unknown-unknown"
TARGETS = ("linux/amd64", "linux/arm64", "windows/amd64", "windows/arm64",
           "darwin/arm64", "linux/386", "windows/386", "linux/arm")


def plan(request):
    if not request:
        request = [platform_target(platform.system(), platform.machine())[0]]
    if request == ["assets"]:
        return ()
    if request == ["all"]:
        return TARGETS
    for target in request:
        if target not in TARGETS:
            raise ValueError(f"Unknown desktop target {target}. See PLATFORMS.md.")
    return request


def run(*args, cwd=ROOT, **options):
    subprocess.run(args, cwd=cwd, check=True, **options)


def script(name, *args, **options):
    run(sys.executable, "-IB", "-X", "utf8", HERE / name, *args, **options)


def compile_paper():
    dest = ROOT / "target/blood"
    dest.mkdir(parents=True, exist_ok=True)
    run("blood", "pkg", "fetch")
    for package, module in (("web", "paper"), ("client", "client")):
        run("blood", "build", package + ".root", "--emit", "cdylib", "--target", WASM,
            "-o", dest / (module + ".wasm"))


def build(request):
    if os.name == "posix":
        os.umask(0o077)
    os.chdir(ROOT)
    if request == ["wasm"]:
        compile_paper()
        return
    targets = plan(request)
    out = Path(os.environ.get("PAPER_DIST") or HERE / "dist").resolve()
    cache = Path(os.environ.get("PAPER_CACHE") or out / "dependencies").resolve()
    compile_paper()
    for folder in (cache, out / "bin", out / "speech"):
        folder.mkdir(parents=True, exist_ok=True)
    script("assets.py", cache, out / "speech")
    with (out / "THIRD-PARTY.txt").open("wb") as notices:
        script("notices.py", cache, stdout=notices)
    script("package.py", out, "manifest")
    for target in targets:
        system, cpu = target.split("/")
        ext = ".exe" if system == "windows" else ""
        binary = out / "bin" / f"{system}-{cpu}{ext}"
        print("Building", target, flush=True)
        cross.build(target, binary)
        script("package.py", out, target)


if __name__ == "__main__":
    try:
        build(sys.argv[1:])
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
