"""Use two locally signed builds in the fresh AVD that holds the synthetic 47-path sheet."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
import zlib
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

sys.path.insert(0, str(Path.cwd() / "tests/blood"))
from android import example

APP = "dev.inkmosphere"
HEAD = b"Digital Paper 1\t"


def events(data):
    assert data.startswith(HEAD) and data.endswith(b"\n")
    result = []
    for base, row in enumerate(data[len(HEAD) :].splitlines()):
        crc, raw = row.split(b"\t")
        assert int(crc) == zlib.crc32(raw)
        item = json.loads(raw)
        assert item["base"] == base
        delta = item["change"]
        assert delta["kind"] == "draw"
        result.append(delta["points"])
    return result


def difference(early, late):
    # Allow a boundary pixel to move, but no extra line can appear.
    a, b = (x.convert("L").point(lambda v: 255 if v < 112 else 0) for x in (early, late))
    assert a.getbbox() and b.getbbox()
    for src, dst in ((a, b), (b, a)):
        assert ImageChops.subtract(src, dst.filter(ImageFilter.MaxFilter(3))).getbbox() is None
    r, g, b = ImageChops.difference(early, late).split()
    n = ImageChops.lighter(ImageChops.lighter(r, g), b).histogram()[0]
    print(
        "PASS both apps rendered the same saved ink,",
        f"{n / (early.width * early.height):.5%}",
        "of all pixels identical",
        flush=True,
    )


def run(opts):
    assert re.fullmatch("emulator-[0-9]+", opts.serial)
    out = opts.output
    out.mkdir(parents=True, exist_ok=False)

    def adb(*args):
        return subprocess.run(
            ["adb", "-s", opts.serial, *args], check=True, stdout=subprocess.PIPE, timeout=opts.timeout
        ).stdout

    def shell(*args):
        return adb("shell", *args).decode().strip()

    def journal():
        return adb("exec-out", "run-as", APP, "cat", "no_backup/drawing.paper")

    def check_apk(apk):
        path = shell("pm", "path", APP)
        assert re.fullmatch(r"package:/data/app/[-=a-zA-Z0-9_./~]+/base\.apk", path), path
        assert shell("sha256sum", path[8:]).split()[0] == hashlib.sha256(apk.read_bytes()).hexdigest()

    def swap(apk, name, ink):
        assert journal() == ink
        shell("am", "force-stop", APP)
        assert b"Success" in adb("install", "-r", "-t", "-d", str(apk))
        assert journal() == ink
        check_apk(apk)
        print(
            "PASS installed",
            name,
            "over the previous test build, kept all",
            len(events(ink)),
            "events byte for byte",
            flush=True,
        )

    def open_paper(label, ink):
        shell("am", "force-stop", APP)
        shell("input", "keyevent", "KEYCODE_WAKEUP")
        shell("wm", "dismiss-keyguard")
        launch = shell("am", "start", "-W", "-n", APP + "/.PaperActivity")
        assert "Status: ok" in launch, launch
        until = time.monotonic() + opts.timeout
        while time.monotonic() < until:
            focus = shell("dumpsys window displays | grep mCurrentFocus= || true")
            if APP + "/" in focus:
                data = adb("exec-out", "screencap", "-p")
                (out / (label + ".png")).write_bytes(data)
                with Image.open(BytesIO(data)) as image:
                    assert image.size == (540, 960)
                    page = image.convert("RGB").crop((5, 65, 535, 895))
                hist = page.convert("L").histogram()
                if sum(hist[:112]) > 250 and sum(hist[240:]) > 0.9 * page.width * page.height:
                    assert journal() == ink
                    print("PASS", label, sum(hist[:112]), "ink pixels", flush=True)
                    return page
            time.sleep(1)
        raise RuntimeError("No visible test paper")

    def draw(label, ink, coords):
        assert APP + "/" in shell("dumpsys window displays | grep mCurrentFocus= || true")
        shell("input", "swipe", *map(str, coords), "1200")
        deadline = time.monotonic() + opts.timeout
        while time.monotonic() < deadline:
            after = journal()
            if after != ink and after.endswith(b"\n"):
                break
            time.sleep(1)
        assert after.startswith(ink) and len(events(after)) == len(events(ink)) + 1
        line = events(after)[-1]
        assert len(line) > 1 and line[0][0] < line[-1][0]
        print("PASS", label, "appended one complete stroke with", len(line), "points", flush=True)
        return after

    assert shell("getprop", "ro.kernel.qemu") == "1"
    assert adb("emu", "avd", "name").decode().splitlines()[0] == "Paper37"
    first = journal()
    paths = example()
    assert len(paths) == 47
    assert events(first) == [[[x - 1356, y] for x, y in line] for line in paths]
    assert first == (opts.evidence / "android.paper").read_bytes()
    check_apk(opts.blood)
    print("PASS test AVD, local build, exact 47-path fixture and all checksums", flush=True)
    a = open_paper("blood47", first)
    swap(opts.prior, "0.5.1", first)
    b = open_paper("original47", first)
    difference(a, b)
    extended = draw("0.5.1", first, (140, 278, 402, 245))
    c = open_paper("original48", extended)
    swap(opts.blood, "0.6.0", extended)
    d = open_paper("blood48", extended)
    difference(c, d)
    final = draw("0.6.0", extended, (140, 675, 402, 709))
    e = open_paper("blood49", final)
    swap(opts.prior, "0.5.1", final)
    f = open_paper("original49", final)
    difference(e, f)
    swap(opts.blood, "0.6.0", final)
    g = open_paper("restored49", final)
    difference(e, g)
    assert final.startswith(extended) and extended.startswith(first)
    assert journal() == final and len(events(final)) == 49
    print(
        "PASS restored Blood with both added strokes, 49 records, SHA-256",
        hashlib.sha256(final).hexdigest(),
        flush=True,
    )
    shell("am", "force-stop", APP)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("serial")
    ap.add_argument("evidence", type=Path)
    ap.add_argument("prior", type=Path)
    ap.add_argument("blood", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--timeout", type=int, default=850)
    run(ap.parse_args())
