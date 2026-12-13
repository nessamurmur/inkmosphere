"""Assemble notices for the shipped runtimes using the locked Cargo tree."""
import os
from pathlib import Path
import subprocess
import sys
import tarfile

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base / "portable"))
from dependency import get  # noqa: E402


def command(*cmd):
    return subprocess.check_output(cmd, text=True, cwd=base).strip()


cache = Path(sys.argv[1])
uuid = get(cache / "uuid-9.0.0.tgz", "https://registry.npmjs.org/uuid/-/uuid-9.0.0.tgz",
           "567f987accbdaf335dc77e9d387b296965dae6831e941b6bb29c0ba29c47634f")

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
add("KittenML KittenTTS 2 Nano English int4, Grace, vocabulary and pronunciation data", apache.read_text())
ort = "https://raw.githubusercontent.com/microsoft/onnxruntime/v1.31.1/"
add("ONNX Runtime Web 1.31.1", get(cache / "ort-license.txt", ort + "LICENSE",
    "2f07c72751aed99790b8a4869cf2311df85a860b22ded05fa22803587a48922c").read_text(encoding="utf-8"))
add("ONNX Runtime third-party notices", get(cache / "ort-notices.txt", ort + "ThirdPartyNotices.txt",
    "143764b952fdb1a7c69ce653bfba74a7744d6a8a573bfb73e235fba356c83de3").read_text(encoding="utf-8"))
add("CMU Pronouncing Dictionary", get(cache / "cmu-license.txt",
    "https://raw.githubusercontent.com/cmusphinx/cmudict/b1deafe58509b67c2f5617b3260c341dfff1db6c/LICENSE",
    "bd4ce8e44170a5f9f481310ca85c51de3c4f851a65e679b40e603b143bd3542a").read_text(encoding="utf-8"))

print("""Inkmosphere · third-party notices

The desktop launcher uses Go. The shared drawing engine is compiled from
the project's Rust sources and the crates listed here. The Android and
desktop speech assets include vosk-browser 0.0.8 and the Alpha Cephei
small US English Vosk model 0.15. Inkmosphere replaces three generated
JavaScript bindings in the vosk-browser worker with static functions and
uses a memory-only filesystem for the speech model.

For readback, Inkmosphere extracts Grace from the KittenTTS 2 Nano
voice pack and uses its English model and CMUdict-derived phonemes.
The worker bundles the ONNX Runtime Web module with the reader.

https://huggingface.co/KittenML/kitten-tts-2-nano
https://github.com/cmusphinx/cmudict
https://github.com/microsoft/onnxruntime
https://github.com/ccoreilly/vosk-browser
https://github.com/alphacep/vosk-api
https://alphacephei.com/vosk/models
https://github.com/kaldi-asr/kaldi
""")
for terms, names in notices.items():
    print("\n"+"="*72+"\n"+"\n".join(names)+"\n\n"+terms+"\n")
