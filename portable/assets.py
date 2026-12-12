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
import urllib.request
import zipfile

from static_speech import static_worker

here = Path(__file__).resolve().parent
root = here.parent
cache = Path(sys.argv[1]).resolve()
cache.mkdir(parents=True, exist_ok=True)
assets = here / "host/assets"
assets.mkdir(exist_ok=True)
speech = Path(sys.argv[2]).resolve()
speech.mkdir(parents=True, exist_ok=True)

def get(name, url, expected):
    path = cache / name
    if not path.exists():
        with urllib.request.urlopen(url, timeout=120) as src:
            data = src.read(50_000_001)
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Archive verification failed for " + name)
        path.write_bytes(data)
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Archive verification failed for " + name)
    return path

browser = get("browser.tgz", "https://registry.npmjs.org/vosk-browser/-/vosk-browser-0.0.8.tgz",
              "fd16fc7e64c935d7a79cf07c8f67d84232b6485376a59144af8a234979a9a4b4")
with tarfile.open(browser) as package:
    (assets/"vosk.js").write_bytes(static_worker(package.extractfile("package/dist/vosk.js").read()))
model = get("model.zip", "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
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

# Trace both arrowheads as part of their shafts to support directional playback.
paths = []
for line in (root/"examples/workflow.txt").read_text().splitlines():
    c = list(map(int,line.split()))
    paths.append(list(zip(c[::2],c[1::2],strict=True)))
for index in [28,18,9]:
    paths[index][-1] = paths[index+1][1]
    paths[index] += paths.pop(index + 1)
sample = [dict(id=f"sample-{i+1}",base=i,change=dict(kind="draw",points=p)) for i,p in enumerate(paths)]
(assets/"sample.json").write_text(json.dumps(sample,separators=(",",":")))
for script in (here/"web").iterdir():
    if script.suffix in {".html",".js",".css"}:
        shutil.copyfile(script,assets/script.name)
target = Path(json.loads(subprocess.check_output(
    ["cargo","metadata","--format-version=1","--locked","--no-deps"], cwd=root))["target_directory"])
shutil.copyfile(target/"wasm32-unknown-unknown/release/inkmosphere_web.wasm",assets/"paper.wasm")
