"""Prepare the local-only web assets. Dependency archives are verified before use."""
import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import zipfile

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here))
from dependency import get  # noqa: E402
from sample import example_events  # noqa: E402
from static_speech import static_worker  # noqa: E402
from embed import checked_assets  # noqa: E402

root = here.parent
cache = Path(sys.argv[1]).resolve()
cache.mkdir(parents=True, exist_ok=True)
assets = here / "host/assets"
assets.mkdir(exist_ok=True)
speech = Path(sys.argv[2]).resolve()
speech.mkdir(parents=True, exist_ok=True)

browser = get(cache / "browser.tgz", "https://registry.npmjs.org/vosk-browser/-/vosk-browser-0.0.8.tgz",
              "fd16fc7e64c935d7a79cf07c8f67d84232b6485376a59144af8a234979a9a4b4")
with tarfile.open(browser) as package:
    (assets/"vosk.js").write_bytes(static_worker(package.extractfile("package/dist/vosk.js").read()))
model = get(cache / "model.zip", "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
            "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498")
dest = speech/"model.tar.gz"
if not dest.exists():
    with zipfile.ZipFile(model) as archive, gzip.GzipFile(str(dest)+".part", "wb", compresslevel=5, mtime=0) as gz:
        with tarfile.open(fileobj=gz,mode="w",format=tarfile.USTAR_FORMAT) as tar:
            for member in archive.infolist():
                info = tarfile.TarInfo("model/" + member.filename.split("/",1)[1])
                if member.is_dir():
                    info.type = tarfile.DIRTYPE
                    info.mode = 0o755
                    tar.addfile(info)
                    continue
                data = archive.read(member)
                info.size = len(data)
                tar.addfile(info,io.BytesIO(data))
    Path(str(dest)+".part").replace(dest)
with gzip.open(dest, "rb") as data:
    if hashlib.file_digest(data, "sha256").hexdigest() != "c16fdddf54ed4182ffc50858c0bba108d8f669ae07272b458089b2d5532f5003":
        raise ValueError("Unexpected speech archive. Choose a fresh output directory.")

kitten = "https://huggingface.co/KittenML/kitten-tts-2-nano/resolve/0843ae614780b04e4260c91b601e374c4b81250d/"
for source, name, digest in (
    ("kitten_tts_2_nano_en_int4.onnx", "english.bin", "f6a5c905c0cdc079c224dd569e934dd7aa1a3fd10b045624b34d3128779c21c2"),
    ("g2p/cmu_misaki_us.json", "words.json", "ae564e1a76df3501058a5ec99d135d016759c9475042fb6c3811374daee1ef04"),
    ("vocab.json", "vocab.json", "f96ba7baac25095152c28d9d23bca33685cd7411aad802f9fb1c9a3d2b06d046"),
):
    shutil.copyfile(get(cache / Path(source).name, kitten + source, digest), assets / name)
voices = get(cache / "voices_en.npz", kitten + "voices_en.npz",
             "8dd673489b0130f23dd32d8c8b7cd49cf454cad029eaa6f0cd8c0f386c374e3e")
with zipfile.ZipFile(voices) as archive:
    # Skip the NPY v1 header and keep only Grace's 510 × 256 little-endian floats.
    voice = archive.read("grace.npy")
    (assets / "style.bin").write_bytes(voice[10 + int.from_bytes(voice[8:10], "little"):])

runtime = get(cache / "onnxruntime-web-1.31.1.tgz",
              "https://registry.npmjs.org/onnxruntime-web/-/onnxruntime-web-1.31.1.tgz",
              "bdccdb9fbb9ab537247c0c734e9b1d2b1b338b4f2a09faa58f0dc1cfa27c312c")
with tarfile.open(runtime) as package, TemporaryDirectory() as work:
    wasm = package.extractfile("package/dist/ort-wasm-simd-threaded.wasm")
    (assets / "runtime.wasm").write_bytes(wasm.read())
    js = "ort.wasm.bundle.min.mjs"
    (Path(work) / js).write_bytes(package.extractfile("package/dist/" + js).read())
    shutil.copyfile(root / "scripts/opencode/abi.mjs", Path(work) / "abi.mjs")
    worker = subprocess.check_output([
        "esbuild", "--bundle", "--format=esm", "--platform=browser", "--target=chrome120",
        "--minify", "--legal-comments=inline",
    ], cwd=work, input=(here / "reader.js").read_bytes())
    (assets / "reader.js").write_bytes(worker)

(assets/"sample.json").write_text(json.dumps(example_events(),separators=(",",":")))
for script in (here/"web").iterdir():
    if script.suffix in {".html",".js",".css"}:
        shutil.copyfile(script,assets/script.name)
# Modules in the local WebView resolve paths relative to its asset root.
shutil.copyfile(root/"scripts/opencode/abi.mjs", assets/"abi.js")
runtime = assets/"runtime.js"
runtime.write_text(runtime.read_text().replace("../../scripts/opencode/abi.mjs", "./abi.js"))
shutil.copyfile(root/"target/blood/paper.wasm", assets/"paper.wasm")
checked_assets(assets)
