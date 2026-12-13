"""Write notices for the components shipped by package-linux.sh."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "portable"))
from dependency import get  # noqa: E402


def run(*args):
    return subprocess.check_output(args, text=True, cwd=root).strip()


def licenses(folder):
    return sorted(p for p in folder.iterdir() if p.is_file()
                  and p.name.upper().startswith(("LICENSE", "LICENCE", "COPYING", "UNLICENSE", "NOTICE")))


dest = Path(sys.argv[1])
cache = Path(os.environ.get("PAPER_CACHE") or root / "target/dependencies")
sources = Path(os.environ.get("CARGO_HOME") or Path.home()/".cargo") / "registry/src"
crates = run("cargo", "tree", "--locked", "-p", "digital-paper", "--edges", "normal",
             "--prefix", "none", "--no-dedupe", "--format", "{p} {l}")
texts = {}


def add(name, path):
    texts.setdefault(path.read_text(encoding="utf-8").strip(), set()).add(name)


for item in sorted(set(crates.splitlines())):
    name, version, *_ = item.split()
    if name in ("digital-paper", "inkmosphere-core"):
        continue
    directory = next(sources.glob(f"*/{name}-{version[1:]}"))
    files = licenses(directory)
    if not files and name.startswith("iced_"):
        files = licenses(next(sources.glob("*/iced-0.14.0")))
    if not files and name in ("lyon_path", "lyon_geom"):
        files = [get(cache/"lyon-mit.txt",
                     "https://raw.githubusercontent.com/nical/lyon/56219c95c658d4f39de7b190d98e57d5773ba241/LICENSE-MIT",
                     "80f275e90d799911ed3830a7f242a2ef5a4ade2092fe0aa07bfb2d2cf2f2b95e")]
    if not files:
        raise ValueError("Missing crate notice for " + name)
    for path in files:
        add(item, path)

for package in tomllib.loads((root/"sheet/manifest.toml").read_text())["packages"]:
    name = package["name"]
    if (dest/"runtime/sheet"/name).is_dir():
        for file in licenses(root/"sheet/build/packages"/name):
            add(name + " " + package["version"], file)
add("Fira Sans, bundled by Iced", get(cache/"fira-ofl.txt",
    "https://raw.githubusercontent.com/google/fonts/main/ofl/firasans/OFL.txt",
    "8f24842e9174beda18a556c2ae7d54f5dc444340c19a3a9ef77e23bca366adbd"))
otp = run("erl", "-noshell", "-eval", "io:put_chars(erlang:system_info(otp_release)),halt().")
add("Erlang/OTP " + otp + " runtime, Ericsson AB and contributors. https://www.erlang.org/",
    get(cache/"otp-license.txt", "https://raw.githubusercontent.com/erlang/otp/OTP-27.3.4.1/LICENSE.txt",
        "809fa1ed21450f59827d1e9aec720bbc4b687434fa22283c6cb5dd82a47ab9c0"))
standard = Path(run("rustc", "--print", "sysroot"))/"share/doc/rust/COPYRIGHT-library.html"
if standard.is_file():
    shutil.copyfile(standard, dest/"COPYRIGHT-library.html")
with (dest/"THIRD-PARTY.txt").open("w", encoding="utf-8") as out:
    print("Inkmosphere for Linux. Speech notices are in speech/NOTICE.txt.", file=out)
    print(run("rustc", "--version"), "https://www.rust-lang.org/policies/licenses", file=out)
    for text, packages in texts.items():
        print("\n", *sorted(packages), "", text, sep="\n", file=out)
