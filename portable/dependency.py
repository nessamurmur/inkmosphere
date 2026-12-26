import hashlib
import urllib.request

ONNX_RUNTIME = "1.31.1"
VOSK_BROWSER = "0.0.8"


def get(path, url, expected):
    cached = path.exists()
    if cached:
        data = path.read_bytes()
    else:
        with urllib.request.urlopen(url, timeout=120) as src:
            data = src.read(50_000_001)
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Dependency verification failed for " + path.name)
    if not cached:
        path.write_bytes(data)
    return path


def vosk_model(cache):
    return get(cache / "model.zip", "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
               "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498")
