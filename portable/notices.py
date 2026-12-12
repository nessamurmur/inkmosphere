"""Assemble notices for the shipped runtimes using the locked Cargo tree."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import urllib.request

base = Path(__file__).resolve().parents[1]


def command(*cmd):
    return subprocess.check_output(cmd, text=True, cwd=base).strip()


cache = Path(sys.argv[1])
uuid = cache / "uuid-9.0.0.tgz"
if not uuid.exists():
    with urllib.request.urlopen("https://registry.npmjs.org/uuid/-/uuid-9.0.0.tgz",timeout=45) as file:
        uuid.write_bytes(file.read(1_000_000))
if hashlib.sha256(uuid.read_bytes()).hexdigest() != "567f987accbdaf335dc77e9d387b296965dae6831e941b6bb29c0ba29c47634f":
    raise ValueError("UUID archive does not match")

cargo = Path(os.environ.get("CARGO_HOME", Path.home()/".cargo"))
go = Path(command("go", "env", "GOROOT"))
tree = command("cargo", "tree", "--locked", "--target", "wasm32-unknown-unknown", "-p",
               "inkmosphere-web", "--prefix", "none", "--format", "{p} {l}",
               "--edges", "normal", "--no-dedupe")
notices = {}


def add(name, content):
    notices.setdefault(content.strip(),[]).append(name)


for item in sorted(set(tree.splitlines())):
    name, version, *_ = item.split()
    if name.startswith("inkmosphere-"):
        continue
    directory = next((cargo/"registry/src").glob("*/"+name+"-"+version[1:]))
    files = [p for p in directory.glob("LICENSE*") if p.is_file()]
    if not files:
        raise ValueError("Missing license for " + item)
    for path in files:
        add(item, path.read_text())
add("Go standard library and Go vendored modules", (go/"LICENSE").read_text())
for path in sorted((go/"src/vendor").rglob("LICENSE")):
    add("Go "+path.parent.relative_to(go/"src/vendor").as_posix(),path.read_text())
with tarfile.open(uuid) as package:
    add("uuid 9.0.0", package.extractfile("package/LICENSE.md").read().decode())
apache = next((cargo/"registry/src").glob("*/serde-*/LICENSE-APACHE"))
add("vosk-browser 0.0.8, Vosk, Kaldi and vosk-model-small-en-us-0.15", apache.read_text())

print("""Inkmosphere · third-party notices

The desktop launcher uses Go. The shared drawing engine is compiled from
the project's Rust sources and the crates listed here. The Android and
desktop speech assets include vosk-browser 0.0.8 and the Alpha Cephei
small US English Vosk model 0.15. Inkmosphere replaces three generated
JavaScript bindings in the vosk-browser worker with static functions and
uses a memory-only filesystem for the speech model.

https://github.com/ccoreilly/vosk-browser
https://github.com/alphacep/vosk-api
https://alphacephei.com/vosk/models
https://github.com/kaldi-asr/kaldi
""")
for terms, names in notices.items():
    print("\n"+"="*72+"\n"+"\n".join(names)+"\n\n"+terms+"\n")
