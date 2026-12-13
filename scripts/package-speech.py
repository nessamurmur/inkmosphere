"""Prepare offline US English speech recognition for the native Linux x64 app."""
import os
from pathlib import Path
import sys
import zipfile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "portable"))
from dependency import get  # noqa: E402

dest = Path(sys.argv[1])
cache = Path(os.environ.get("PAPER_CACHE") or root / "target/dependencies")
cache.mkdir(parents=True, exist_ok=True)

wheel = "vosk-0.3.45-py3-none-manylinux_2_12_x86_64.manylinux2010_x86_64.whl"
runtime = get(cache / wheel,
              "https://files.pythonhosted.org/packages/fc/ca/83398cfcd557360a3d7b2d732aee1c5f6999f68618d1645f38d53e14c9ff/" + wheel,
              "25e025093c4399d7278f543568ed8cc5460ac3a4bf48c23673ace1e25d26619f")
model = get(cache / "model.zip", "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
            "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498")
apache = get(cache / "vosk-COPYING", "https://raw.githubusercontent.com/alphacep/vosk-api/v0.3.45/COPYING",
             "bb618af833c817ab01c1564bd3ec75ba4b4f9cf30910a4a2168e30a674ee8cc6")
openblas = get(cache / "openblas-license.txt", "https://raw.githubusercontent.com/OpenMathLib/OpenBLAS/v0.3.21/LICENSE",
               "190b5a9c8d9723fe958ad33916bd7346d96fab3c5ea90832bb02d854f620fcff")

dest.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(runtime) as archive:
    (dest / "libvosk.so").write_bytes(archive.read("vosk/libvosk.so"))
with zipfile.ZipFile(model) as archive:
    for entry in archive.infolist():
        if not entry.is_dir():
            path = dest / "model" / entry.filename.removeprefix("vosk-model-small-en-us-0.15/")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.read(entry))
(dest / "NOTICE.txt").write_text(
    "Vosk 0.3.45 and vosk-model-small-en-us-0.15 by Alpha Cephei, Kaldi and OpenFst\n"
    "https://github.com/alphacep/vosk-api\nhttps://alphacephei.com/vosk/models\n\n"
    + apache.read_text(encoding="utf-8") + "\nOpenBLAS\n\n" + openblas.read_text(encoding="utf-8"),
    encoding="utf-8",
)
