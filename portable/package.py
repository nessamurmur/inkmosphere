"""Package a launcher and its exact speech model with a minimal user guide."""
from pathlib import Path
import hashlib
import json
import os
import plistlib
import stat
import sys
import zipfile


def write(archive, name, data, executable=False):
    entry = zipfile.ZipInfo("Inkmosphere/" + name, date_time=(2026,1,1,0,0,0))
    entry.create_system = 3
    entry.external_attr = (stat.S_IFREG | (0o755 if executable else 0o644)) << 16
    compression = zipfile.ZIP_STORED if name.endswith(".gz") else zipfile.ZIP_DEFLATED
    archive.writestr(entry, data, compress_type=compression, compresslevel=6)


def contents(out, system):
    """One source for the install manifest and every packaged companion file."""
    root = Path(__file__).resolve().parents[1]
    metadata = (root/"portable/host/version.json").read_bytes()
    release = json.loads(metadata)
    exe = "inkmosphere.exe" if system == "windows" else "inkmosphere"
    speech = "speech/model.tar.gz"
    files = {}

    def add(name, data, executable=False):
        files[name] = (data.encode() if isinstance(data, str) else data, executable)

    if system == "darwin":
        app = "Inkmosphere.app/Contents/"
        exe = app + "MacOS/inkmosphere"
        speech = app + "Resources/" + speech
        add(app+"Info.plist", plistlib.dumps({
            "CFBundleIdentifier": "dev.inkmosphere.desktop",
            "CFBundleExecutable":"inkmosphere", "CFBundleName":"Inkmosphere",
            "CFBundleInfoDictionaryVersion":"6.0", "CFBundlePackageType":"APPL",
            "CFBundleVersion":str(release["build"]),
            "CFBundleShortVersionString":release["version"],
            "LSUIElement":True,
        }))
    add(speech, (out/"speech/model.tar.gz").read_bytes())
    if system == "windows":
        add("Open example.cmd", '@echo off\r\n"%~dp0inkmosphere.exe" --sample\r\n')
    else:
        suffix = "command" if system=="darwin" else "sh"
        add("open-example."+suffix,
              '#!/bin/sh\ncd "$(dirname "$0")" || exit 1\nexec "./'+exe+'" --sample\n', True)
    add("START-HERE.md", (root/"portable/START-HERE.md").read_bytes())
    add("PROJECT.md", (root/"portable/PROJECT.md").read_bytes())
    add("LICENSE", (root/"LICENSE").read_bytes())
    add("version.json", metadata)
    add("THIRD-PARTY.txt", (out/"THIRD-PARTY.txt").read_bytes())
    config = json.loads((root/"scripts/mcporter.json").read_bytes())
    config["mcpServers"]["inkmosphere"]["command"] = "./"+exe
    add("mcporter.json", json.dumps(config,indent=2)+"\n")
    plugin = (root/"scripts/opencode/index.js").read_text()
    if plugin.count('"../inkmosphere"') != 1:
        raise ValueError("Check the OpenCode command path")
    add("opencode/index.js", plugin.replace('"../inkmosphere"', json.dumps("../"+exe)))
    for name in ["connected.mjs", "abi.mjs"]:
        add("opencode/" + name, (root/"scripts/opencode"/name).read_bytes())
    add("opencode/client.wasm", (root/"target/blood/client.wasm").read_bytes())
    for item in sorted((root/"examples/worker").iterdir()):
        if item.suffix in (".md",".py",".txt") and item.is_file():
            add("example/"+item.name, item.read_bytes())
    return exe, files


def main():
    out = Path(sys.argv[1])
    if sys.argv[2] == "manifest":
        manifest = {}
        for system in ("linux", "windows", "darwin"):
            exe, files = contents(out, system)
            manifest[system] = dict(exe=exe, files={
                name: {"sha256": hashlib.sha256(data).hexdigest(), "executable": executable}
                for name, (data, executable) in files.items()
            })
        path = Path(__file__).resolve().parent/"host/bundle.json"
        path.write_text(json.dumps(manifest, sort_keys=True, separators=(",", ":")))
        return
    system, arch = sys.argv[2].split("/")
    label = {"linux":"Linux","windows":"Windows","darwin":"macOS"}[system]
    cpu = {"amd64":"x64","arm64":"ARM64","arm":"ARMv7","386":"x86"}[arch]
    ext = ".exe" if system == "windows" else ""
    binary = out/"bin"/(system+"-"+arch+ext)
    exe, files = contents(out, system)
    artifact = out / f"Inkmosphere-{label}-{cpu}.zip"
    temp = artifact.with_suffix(".zip.part")
    with zipfile.ZipFile(temp, "w") as bundle:
        write(bundle, exe, binary.read_bytes(), True)
        for name, (data, executable) in files.items():
            write(bundle, name, data, executable)
    with zipfile.ZipFile(temp) as archive:
        if archive.testzip() is not None:
            raise ValueError("ZIP verification failed")
    os.replace(temp,artifact)
    print(artifact.name)


if __name__ == "__main__":
    main()
