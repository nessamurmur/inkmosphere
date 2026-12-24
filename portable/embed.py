"""Build the read-only resource section consumed by the Blood launcher.

All offsets are relative to the beginning of this section. The footer also
works in a Mach-O section followed by a linker-generated code signature.
"""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
MAGIC = b"Inkmosphere package 1\t"
ASSETS = frozenset("""
    abi.js answers.js engine.js english.bin index.html input.js motion.js narrator.js
    paper.css paper.js paper.wasm reader.js record.js runtime.js runtime.wasm
    sample.json style.bin vocab.json voice.js vosk.js words.json
""".split())


def checked_assets(assets):
    """An ignored build directory must never leak into a desktop archive or APK."""
    present = {p.name for p in assets.iterdir()}
    if present != ASSETS:
        raise ValueError(f"Unexpected or missing files in {assets}: {sorted(ASSETS ^ present)}")
    files = sorted(assets.iterdir())
    if any(p.is_symlink() or not p.is_file() for p in files):
        raise ValueError(f"Expected only regular files in {assets}")
    return files


def pack(target, assets=HERE / "host/assets", manifest=HERE / "host/bundle.json"):
    system, _ = target.split("/")
    index = json.loads(manifest.read_bytes())[system]
    index.update(target=target, assets={})
    body = bytearray()
    for file in [HERE/"host/version.json", *checked_assets(assets)]:
        data = file.read_bytes()
        index["assets"]["assets/"+file.name] = dict(start=len(body), size=len(data),
                                                     sha256=sha256(data).hexdigest())
        body.extend(data)
    directory = json.dumps(index, sort_keys=True, separators=(",", ":")).encode()
    footer = f"{len(body):012d}{len(directory):012d}".encode() + MAGIC
    return bytes(body) + directory + footer


def assemble(program, target, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    part = output.with_suffix(output.suffix+".tmp")
    with program.open("rb") as source, part.open("wb") as dest:
        shutil.copyfileobj(source, dest)
        dest.write(pack(target))
    part.chmod(0o755)
    part.replace(output)


if __name__ == "__main__":
    assemble(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
