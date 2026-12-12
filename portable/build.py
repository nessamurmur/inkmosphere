"""Build the portable paper and desktop packages without a platform shell."""

from contextlib import nullcontext
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
HOST = HERE / "host"
WASM = "wasm32-unknown-unknown"
TARGETS = ("linux/amd64", "linux/arm64", "windows/amd64", "windows/arm64",
           "darwin/arm64", "linux/386", "windows/386", "linux/arm")


def plan(request):
    if not request:
        host = subprocess.check_output(["go", "env", "GOHOSTOS", "GOHOSTARCH"], cwd=HOST, text=True)
        request = ["/".join(host.splitlines())]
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
    # Probe the same Rust sysroot and target that Cargo will build against.
    sysroot = os.environ.get("PAPER_WASM_SYSROOT")
    flags = ["--sysroot=" + sysroot] if sysroot else []
    lib = subprocess.check_output(
        ["rustc", *flags, "--target", WASM, "--print", "target-libdir"], cwd=ROOT, encoding="utf-8")
    if not next(Path(lib.strip()).glob("libstd-*.rlib"), None):
        raise ValueError(f"Missing Rust support for {WASM}. With rustup, run "
                         f"'rustup target add {WASM}' for this toolchain or use a matching desktop ZIP.")
    cargo = Path(os.environ.get("CARGO_HOME") or Path.home() / ".cargo")
    flags += [f"--remap-path-prefix={ROOT}=.", f"--remap-path-prefix={cargo}=registry"]
    env = dict(os.environ, CARGO_PROFILE_RELEASE_OPT_LEVEL="s", CARGO_PROFILE_RELEASE_STRIP="symbols",
               CARGO_ENCODED_RUSTFLAGS="\x1f".join(flags))
    run("cargo", "build", "--locked", "-p", "inkmosphere-web", "--release", "--target", WASM, env=env)


def build(request):
    if os.name == "posix":
        os.umask(0o077)
    os.chdir(ROOT)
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
    if not targets:
        return
    run("go", "vet", "./...", cwd=HOST)
    run("go", "test", "-count=1", "./...", cwd=HOST)
    for target in targets:
        system, cpu = target.split("/")
        ext = ".exe" if system == "windows" else ""
        binary = out / "bin" / f"{system}-{cpu}{ext}"
        print("Building", target, flush=True)
        env = dict(os.environ, CGO_ENABLED="0", GOARM="7", GOOS=system, GOARCH=cpu)
        serial = os.environ.get("PAPER_SERIAL_CACHE") == "1"
        with TemporaryDirectory(dir=out, prefix="gocache.") if serial else nullcontext() as temporary:
            if temporary:
                env["GOCACHE"] = temporary
            run("go", "build", "-buildvcs=false", "-trimpath", "-ldflags=-s -w",
                "-o", binary, ".", cwd=HOST, env=env)
        script("package.py", out, target)


if __name__ == "__main__":
    try:
        build(sys.argv[1:])
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
