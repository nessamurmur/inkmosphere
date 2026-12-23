"""Inspect desktop archives from the release build and check shared mobile files.

This verifies the target headers, support files and program links. It does
not launch any program, install an app or confer trust in a signing key.
"""
import argparse
import base64
import gzip
import hashlib
import io
import json
from pathlib import Path
import plistlib
import struct
import zipfile


root = Path(__file__).resolve().parents[2]
assets = root / "portable/host/assets"
metadata = (root / "portable/host/version.json").read_bytes()
release = json.loads(metadata)
machines = {"Linux-x64": 62, "Linux-x86": 3, "Linux-ARM64": 183, "Linux-ARMv7": 40,
            "Windows-x64": 0x8664, "Windows-x86": 0x14c, "Windows-ARM64": 0xaa64,
            "macOS-ARM64": 0x100000c}
readback = ("reader.js", "runtime.wasm", "english.bin", "style.bin", "vocab.json", "words.json")
web = ("abi.js", "answers.js", "engine.js", "index.html", "input.js", "motion.js", "narrator.js",
       "paper.css", "paper.js", "paper.wasm", "record.js", "runtime.js", "sample.json",
       "voice.js", "vosk.js", *readback)


def inventory(archive, tag, binary, exe):
    """Independently parse Blood's resource section, including on signed Mach-O."""
    system, arch = tag.split("-")
    platform = {"Windows": "windows", "Linux": "linux", "macOS": "darwin"}[system]
    cpu = {"x64": "amd64", "ARM64": "arm64", "ARMv7": "arm", "x86": "386"}[arch]
    magic = b"Inkmosphere package 1\t"
    marker = binary.rindex(magic)
    if system == "macOS":
        assert len(binary) - marker <= 4194304
    else:
        assert marker + len(magic) == len(binary)
    end = marker - 24
    size, length = int(binary[end:end+12]), int(binary[end+12:marker])
    start = end - length - size
    assert start > 0 and 0 < length <= 1048576
    index = json.loads(binary[end-length:end])
    assert index["target"] == platform + "/" + cpu
    assert index["exe"] == exe
    assert set(archive.namelist()) == {"Inkmosphere/" + p for p in (*index["files"], exe)}
    for path, entry in index["files"].items():
        name = "Inkmosphere/" + path
        assert hashlib.sha256(archive.read(name)).hexdigest() == entry["sha256"], name
        assert bool(archive.getinfo(name).external_attr >> 16 & 0o111) == entry["executable"]
    assert archive.read("Inkmosphere/opencode/client.wasm") == (root/"target/blood/client.wasm").read_bytes()
    assert set(index["assets"]) == {"assets/" + p for p in (*web, "version.json")}
    offset = 0
    for path, entry in sorted(index["assets"].items(), key=lambda item: item[1]["start"]):
        assert entry["start"] == offset and 0 < entry["size"] <= 67108864, path
        content = binary[start+offset:start+offset+entry["size"]]
        assert hashlib.sha256(content).hexdigest() == entry["sha256"], path
        name = path.removeprefix("assets/")
        assert content == (metadata if name == "version.json" else (assets/name).read_bytes()), path
        offset += entry["size"]
    assert offset == size


def headers(tag, binary):
    expected = machines[tag]
    narrow = tag.endswith(("x86", "ARMv7"))
    if tag.startswith("Windows-"):
        at = struct.unpack_from("<I", binary, 0x3c)[0]
        assert binary[:2] == b"MZ" and binary[at:at+4] == b"PE\0\0"
        assert struct.unpack_from("<H", binary, at+4)[0] == expected
        assert struct.unpack_from("<H", binary, at+24)[0] == (0x10b if narrow else 0x20b)
    elif tag.startswith("macOS-"):
        assert struct.unpack_from("<II", binary) == (0xfeedfacf, expected)
    else:
        assert binary[:4] == b"\x7fELF" and binary[4] == (1 if narrow else 2)
        assert struct.unpack_from("<H", binary, 18)[0] == expected


def clean(archive):
    names = archive.namelist()
    assert len(names) == len(set(names)) and archive.testzip() is None
    for name in names:
        assert ".." not in Path(name).parts and not name.startswith("/") and "\\" not in name
        assert not name.endswith((".p12", ".jks", ".paper", ".key", ".pem", ".env"))


def voice(data):
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as model:
        assert hashlib.file_digest(model, "sha256").hexdigest() == (
            "c16fdddf54ed4182ffc50858c0bba108d8f669ae07272b458089b2d5532f5003")


def apple(plist):
    assert plist["CFBundleVersion"] == str(release["build"])
    assert plist["CFBundleShortVersionString"] == release["version"]


def desktop(archive, tag):
    exe = "inkmosphere.exe" if tag.startswith("Windows-") else "inkmosphere"
    speech = "speech/model.tar.gz"
    if tag.startswith("macOS-"):
        app = "Inkmosphere.app/Contents/"
        plist = plistlib.loads(archive.read("Inkmosphere/" + app + "Info.plist"))
        apple(plist)
        assert plist["CFBundleExecutable"] == exe and plist["CFBundlePackageType"] == "APPL"
        exe = app + "MacOS/" + exe
        speech = app + "Resources/" + speech
    cmd = json.loads(archive.read("Inkmosphere/mcporter.json"))["mcpServers"]["inkmosphere"]
    assert cmd == {"command": "./" + exe, "args": ["mcp"]}
    assert ("../"+exe).encode() in archive.read("Inkmosphere/opencode/index.js")
    assert archive.getinfo("Inkmosphere/" + exe).external_attr >> 16 & 0o111
    binary = archive.read("Inkmosphere/" + exe)
    headers(tag, binary)
    inventory(archive, tag, binary, exe)
    voice(archive.read("Inkmosphere/" + speech))


def check(path):
    tag = path.stem.removeprefix("Inkmosphere-").removeprefix("v" + release["version"] + "-")
    folder = "Inkmosphere/" if tag in machines else "Inkmosphere-" + tag + "/"
    with zipfile.ZipFile(path) as archive:
        clean(archive)
        for file in (root / "examples/worker").iterdir():
            if file.suffix in (".py", ".md", ".txt"):
                assert archive.read(folder + "example/" + file.name) == file.read_bytes()
        assert archive.read(folder + "PROJECT.md") == (root / "portable/PROJECT.md").read_bytes()
        assert archive.read(folder + "LICENSE") == (root / "LICENSE").read_bytes()
        assert archive.read(folder + "version.json") == metadata
        assert archive.read(folder + "THIRD-PARTY.txt").strip()
        if tag in machines:
            desktop(archive, tag)
        elif tag == "Android":
            data = archive.read(folder + "Inkmosphere-Android.apk")
            with zipfile.ZipFile(io.BytesIO(data)) as apk:
                clean(apk)
                assert "classes.dex" in apk.namelist()
                assert apk.read("assets/version.json") == metadata
                assert apk.read("assets/LICENSE") == (root / "LICENSE").read_bytes()
                voice(apk.read("assets/model.tar.gz"))
                assert {p[7:] for p in apk.namelist() if p.startswith("assets/")} == {
                    *web, "LICENSE", "version.json", "THIRD-PARTY.txt", "model.tar.gz"}
                for name in web:
                    assert apk.read("assets/" + name) == (assets / name).read_bytes()
        elif tag == "iOS-Xcode":
            apple(plistlib.loads(archive.read(folder + "Info.plist")))
            script = archive.read(folder + "generated/main.js")
            assert base64.b64encode((assets/"paper.wasm").read_bytes()) in script
            assert (assets/"sample.json").read_bytes() in script
            for name in ("Paper.swift", "OfflineSpeech.swift", "Inkmosphere.xcodeproj/project.pbxproj"):
                assert archive.read(folder + name) == (root / "portable/ios" / name).read_bytes()
        else:
            raise ValueError("Unrecognized platform " + tag)
    with path.open("rb") as released:
        print("PASS", tag, hashlib.file_digest(released, "sha256").hexdigest(), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("files", type=Path, nargs="+")
    for file in parser.parse_args().files:
        check(file)
