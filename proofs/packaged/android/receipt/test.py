"""Check Android's real chooser in a new, isolated Inkmosphere test emulator."""

import argparse
import base64
import json
import re
import subprocess
import sys
import time
import zlib
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path.cwd() / "tests" / "blood"))
from pixels import compare

from android import read_sheet

PAPER = "dev.inkmosphere"
RECEIVER = "test.local.receipt"


def run(opts):
    assert re.fullmatch("emulator-[0-9]+", opts.serial)

    def adb(*args, check=True):
        p = subprocess.run(
            ["adb", "-s", opts.serial, *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=opts.timeout,
            check=check,
        )
        return p.stdout

    def shell(*args):
        return adb("shell", *args).decode().strip()

    # Never tap on an unrelated target. All papers and apps are test fixtures.
    assert shell("getprop", "ro.kernel.qemu") == "1"
    assert adb("emu", "avd", "name").decode().splitlines()[0] == opts.avd
    assert (opts.avd, opts.paths) in {("Paper37", 47), ("Paper372", 1)}
    dest = opts.out
    dest.mkdir(exist_ok=False, parents=True)

    def journal():
        return adb("exec-out", "run-as", PAPER, "cat", "no_backup/drawing.paper")

    def receipt():
        return adb("exec-out", "run-as", RECEIVER, "cat", "files/received.png", check=False)

    def shot(name):
        data = adb("exec-out", "screencap", "-p")
        assert data.startswith(b"\x89PNG\r\n\x1a\n")
        (dest / (name + ".png")).write_bytes(data)
        print("PASS screenshot", name, flush=True)

    def active(names):
        deadline = time.monotonic() + opts.timeout
        focused = ""
        prev = ""
        while time.monotonic() < deadline:
            focused = shell("dumpsys window displays | grep 'mCurrentFocus=' || true")
            if any(x in focused for x in names):
                print("PASS window", next(x for x in names if x in focused), flush=True)
                return
            if focused != prev:
                print("Waiting for", names, "current", focused[:180], flush=True)
                prev = focused
            time.sleep(1)
        raise RuntimeError("Window did not appear. Last focus " + focused)

    def choice(tag):
        active([PAPER + "/"])
        shell("input", "keycombination", "-t", "80", "KEYCODE_CTRL_LEFT", "KEYCODE_ENTER")
        active(["ChooserActivity", "IntentResolverActivity", "ChooserWrapperActivity"])
        deadline = time.monotonic() + opts.timeout
        while time.monotonic() < deadline:
            dump = "/data/local/tmp/ink-test-" + tag + "-" + str(time.time_ns()) + ".xml"
            print("Waiting for the recipient label", flush=True)
            shell("uiautomator", "dump", "--compressed", dump)
            data = adb("exec-out", "cat", dump)
            if data.startswith(b"<?xml"):
                root = ElementTree.fromstring(data)
                parent = {c: p for p in root.iter("node") for c in p}
                for node in root.iter("node"):
                    if "Ink Receipt" not in (node.get("text", ""), node.get("content-desc", "")):
                        continue
                    # Android can put the text under the navigation bar. Match the
                    # receiver by its exact label and tap the icon in its own cell.
                    if node.get("clickable") != "true":
                        node = parent.get(node)
                    if node is None or node.get("clickable") != "true":
                        continue
                    if not node.get("package", "") in ("com.android.intentresolver", "android"):
                        continue
                    match = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.get("bounds", ""))
                    if not match:
                        continue
                    x, y, x2, y2 = map(int, match.groups())
                    if x2 <= x or y2 <= y or x2 - x > 215:
                        continue
                    shot(tag)
                    print("PASS system chooser lists the local test receiver", flush=True)
                    return (str((x + x2) // 2), str(y + (y2 - y) // 3))
            time.sleep(1)
        raise RuntimeError("No specific local receiver in the chooser, no tap sent")

    saved = journal()
    head = b"Digital Paper 1\t"
    assert saved.startswith(head) and saved.endswith(b"\n")
    lines = []
    for i, row in enumerate(saved[len(head) :].splitlines()):
        crc, body = row.split(b"\t")
        assert zlib.crc32(body) == int(crc)
        event = json.loads(body)
        assert event["base"] == i and event["change"]["kind"] == "draw"
        lines.append(event["change"]["points"])
    assert len(lines) == opts.paths
    reference = read_sheet(opts.prior, lines)
    current = read_sheet(opts.current, lines)
    score = compare(base64.b64encode(reference), base64.b64encode(current))
    assert score >= 0.98
    print(
        "PASS journal and both Linux images",
        len(lines),
        "paths,",
        sum(len(row) for row in lines),
        f"points, {score:.4%} overlap",
        flush=True,
    )
    (dest / "original.png").write_bytes(reference)
    (dest / "blood.png").write_bytes(current)
    if "package:" + RECEIVER not in shell("pm", "list", "packages", RECEIVER).splitlines():
        assert b"Success" in adb("install", "-t", str(opts.receiver))
    path = shell("pm", "path", RECEIVER)
    assert re.fullmatch(r"package:/data/app/[-=a-zA-Z0-9_./~]+/base\.apk", path)
    assert shell("sha256sum", path[8:]).split()[0] == sha256(opts.receiver.read_bytes()).hexdigest()
    assert not receipt().startswith(b"\x89PNG")
    shell("input", "keyevent", "KEYCODE_WAKEUP")
    shell("wm", "dismiss-keyguard")
    shell("am", "start", "-W", "-n", PAPER + "/.PaperActivity")
    active([PAPER + "/"])
    shot("source")
    choice("cancel")
    shell("input", "keyevent", "KEYCODE_BACK")
    active([PAPER + "/"])
    assert saved == journal() and not receipt().startswith(b"\x89PNG")
    print(
        "PASS cancelling in Android delivered nothing and left the private journal unchanged", flush=True
    )
    x, y = choice("choose")
    active(["ChooserActivity", "IntentResolverActivity", "ChooserWrapperActivity"])
    shell("input", "tap", x, y)
    active([RECEIVER + "/"])
    deadline = time.monotonic() + opts.timeout
    observed = receipt()
    while not observed.startswith(b"\x89PNG") and time.monotonic() < deadline:
        time.sleep(0.5)
        observed = receipt()
    assert current == observed
    print(
        "PASS received exactly the Linux MCP PNG",
        len(observed),
        "bytes, SHA-256",
        sha256(observed).hexdigest(),
        flush=True,
    )
    shot("received")
    (dest / "received-by-activity.png").write_bytes(observed)
    assert saved == journal()
    print(
        "PASS native share via the system picker, PNG only and no change to the saved paper", flush=True
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("serial")
    ap.add_argument("avd")
    ap.add_argument("receiver", type=Path)
    ap.add_argument("prior", type=Path)
    ap.add_argument("current", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--paths", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=300)
    run(ap.parse_args())
