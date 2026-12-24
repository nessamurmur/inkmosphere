"""Exercise the native Activity in the disposable Paper372 profile."""

import json
import re
import subprocess
import sys
import tarfile
import zlib
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops

NAME = "dev.inkmosphere"
MAGIC = b"Digital Paper 1\t"


def parse(data):
    assert data.startswith(MAGIC) and data.endswith(b"\n")
    steps = []
    for i, line in enumerate(data[len(MAGIC) :].splitlines()):
        crc, raw = line.split(b"\t")
        assert int(crc) == zlib.crc32(raw)
        delta = json.loads(raw)
        assert delta["base"] == i
        steps.append(delta["change"])
    return steps


def run(serial, native, tool, target):
    assert re.fullmatch("emulator-[0-9]+", serial)
    target.mkdir(exist_ok=False, parents=True)

    def adb(*args):
        return subprocess.run(
            ["adb", "-s", serial, *args], check=True, timeout=1200, stdout=subprocess.PIPE
        ).stdout

    def shell(*args):
        return adb("shell", *args).decode().strip()

    def paper():
        return adb("exec-out", "run-as", NAME, "cat", "no_backup/drawing.paper")

    assert shell("getprop", "ro.kernel.qemu") == "1"
    assert adb("emu", "avd", "name").decode().splitlines()[0] == "Paper372"
    path = shell("pm", "path", NAME)
    assert re.fullmatch(r"package:/data/app/[-=a-zA-Z0-9_./~]+/base\.apk", path)
    assert shell("sha256sum", path[8:]).split()[0] == sha256(native.read_bytes()).hexdigest()
    start = paper()
    (change,) = parse(start)
    assert change["kind"] == "draw" and len(change["points"]) > 1
    assert change["points"][0][0] < change["points"][-1][0]
    (target / "start.paper").write_bytes(start)
    print("PASS Paper372 with the installed test APK and one saved stroke", flush=True)
    assert b"Success" in adb("install", "-t", str(tool))
    shell("am", "force-stop", NAME)
    shell("input", "keyevent", "KEYCODE_WAKEUP")
    shell("wm", "dismiss-keyguard")
    result = shell(
        "am",
        "instrument",
        "-w",
        "-r",
        "-e",
        "fixture",
        sha256(start).hexdigest(),
        "test.local.gestures/.Gestures",
    )
    print(result, flush=True)
    end = paper()
    (target / "finish.paper").write_bytes(end)
    assert end.startswith(start)
    edits = parse(end)
    print("Journal", [e["kind"] for e in edits], flush=True)
    captures = adb("exec-out", "run-as", NAME, "tar", "-C", "cache/gesture-results", "-cf", "-", ".")
    images = {}
    with tarfile.open(fileobj=BytesIO(captures)) as archive:
        for item in archive.getmembers():
            if not item.isfile():
                continue
            name = item.name.removeprefix("./")
            assert re.fullmatch("[a-z]+[.]png", name) and item.size < 4194304
            raw = archive.extractfile(item).read()
            img = Image.open(BytesIO(raw)).convert("RGB")
            assert img.size == (540, 960)
            images[name[:-4]] = img
            (target / name).write_bytes(raw)
    assert "INSTRUMENTATION_CODE: -1" in result and "PASS cancel," in result
    assert [edit["kind"] for edit in edits] == ["draw", "draw", "draw", "erase", "undo_ink", "redo"]
    assert edits[3:] == [
        {"kind": "erase", "stroke_id": 3},
        {"kind": "undo_ink", "edit": 4},
        {"kind": "redo", "edit": 4},
    ]
    for a, b in (
        ("first", "cancel"),
        ("zoom", "ignored"),
        ("zoom", "held"),
        ("zoom", "undo"),
        ("erased", "redo"),
    ):
        assert ImageChops.difference(images[a], images[b]).getbbox() is None
        print("PASS identical canvas for", a, "and", b, flush=True)
    for a, b in (("first", "pen"), ("pen", "zoom"), ("zoom", "erased")):
        box = ImageChops.difference(images[a], images[b]).getbbox()
        assert box, "No visible change"
        print("PASS changed pixels for", a, "to", b, "within", box, flush=True)
    print("PASS all six checksums, preserved original record, correct stroke and edit IDs", flush=True)


if __name__ == "__main__":
    run(sys.argv[1], *map(Path, sys.argv[2:]))
