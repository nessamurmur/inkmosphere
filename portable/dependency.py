import gzip
import hashlib
from http.client import HTTPException, IncompleteRead
import io
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import urllib.request
import zipfile
import zlib

ONNX_RUNTIME = "1.31.1"
VOSK_BROWSER = "0.0.8"
ESBUILD = "0.25.12"
SPEECH_ARCHIVE = "c16fdddf54ed4182ffc50858c0bba108d8f669ae07272b458089b2d5532f5003"
DOWNLOADS = 2


def get(path, url, expected):
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == expected:
        return path
    for _ in range(DOWNLOADS):
        try:
            with urllib.request.urlopen(url, timeout=120) as src:
                data = src.read(50_000_001)
        except IncompleteRead as error:
            data = error.partial
        except (OSError, HTTPException) as error:
            raise ValueError(f"Cannot download {path.name} from {url}. {error}") from None
        actual = hashlib.sha256(data).hexdigest()
        if actual == expected:
            with TemporaryDirectory(dir=path.parent) as work:
                part = Path(work) / path.name
                part.write_bytes(data)
                part.replace(path)
            return path
    raise ValueError(f"Dependency verification failed for {path.name}. "
                     f"Expected SHA-256 {expected}, downloaded {actual} from {url}.")


def check_esbuild():
    found = subprocess.check_output(["esbuild", "--version"], text=True).strip()
    if found != ESBUILD:
        print(f"Warning: found esbuild {found}. Releases use {ESBUILD}, so the bundled scripts may differ.", file=sys.stderr)


def vosk_model(cache):
    return get(cache / "model.zip", "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
               "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498")


def apksig(path):
    return get(path, "https://dl.google.com/dl/android/maven2/com/android/tools/build/apksig/8.7.3/apksig-8.7.3.jar",
               "c070ed1394629d74641aa0906f60b2ffa1ee77e6366a1f93437f59717b1aeb89")


def unpacked(path):
    try:
        with gzip.open(path, "rb") as data:
            return hashlib.file_digest(data, "sha256").hexdigest()
    except (OSError, EOFError, zlib.error):
        return "none"


def speech_archive(model, dest):
    if unpacked(dest) == SPEECH_ARCHIVE:
        return
    part = Path(str(dest)+".part")
    with zipfile.ZipFile(model) as archive, gzip.GzipFile(part, "wb", compresslevel=5, mtime=0) as gz:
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
    actual = unpacked(part)
    if actual != SPEECH_ARCHIVE:
        raise ValueError(f"Unexpected speech archive {dest.name}. Expected SHA-256 {SPEECH_ARCHIVE}, packed {actual}.")
    part.replace(dest)
