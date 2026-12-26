from pathlib import Path
import sys
import tarfile

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base / "portable"))
from dependency import ONNX_RUNTIME, VOSK_BROWSER, get


cache = Path(sys.argv[1])
uuid = get(cache / "uuid-9.0.0.tgz", "https://registry.npmjs.org/uuid/-/uuid-9.0.0.tgz",
           "567f987accbdaf335dc77e9d387b296965dae6831e941b6bb29c0ba29c47634f")

notices = {}


def add(name, content):
    notices.setdefault(content.strip(),[]).append(name)


def terms(file):
    return (base / "notices" / file).read_text(encoding="utf-8")


add("Blood standard library, runtime and packages", terms("Blood.txt"))
add("Hairline rendering", terms("tiny-skia.txt"))
add("Zig compiler runtime", terms("Zig.txt"))
add("Windows builds · mingw-w64", terms("mingw-w64.txt"))
with tarfile.open(uuid) as package:
    add("uuid 9.0.0", package.extractfile("package/LICENSE.md").read().decode())
apache = terms("Apache-2.0.txt")
add(f"vosk-browser {VOSK_BROWSER}, Vosk, Kaldi and vosk-model-small-en-us-0.15", apache)
add("KittenML KittenTTS 2 Nano English int4, Grace, vocabulary and pronunciation data", apache)
ort = f"https://raw.githubusercontent.com/microsoft/onnxruntime/v{ONNX_RUNTIME}/"
add(f"ONNX Runtime Web {ONNX_RUNTIME}", get(cache / "ort-license.txt", ort + "LICENSE",
    "2f07c72751aed99790b8a4869cf2311df85a860b22ded05fa22803587a48922c").read_text(encoding="utf-8"))
add("ONNX Runtime third-party notices", get(cache / "ort-notices.txt", ort + "ThirdPartyNotices.txt",
    "143764b952fdb1a7c69ce653bfba74a7744d6a8a573bfb73e235fba356c83de3").read_text(encoding="utf-8"))
add("CMU Pronouncing Dictionary", get(cache / "cmu-license.txt",
    "https://raw.githubusercontent.com/cmusphinx/cmudict/b1deafe58509b67c2f5617b3260c341dfff1db6c/LICENSE",
    "bd4ce8e44170a5f9f481310ca85c51de3c4f851a65e679b40e603b143bd3542a").read_text(encoding="utf-8"))

print(f"""Inkmosphere · third-party notices

The launcher, editor, drawing engine and OpenCode client use Blood.
The Android and desktop speech assets include vosk-browser {VOSK_BROWSER} and the Alpha Cephei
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
