"""Exercise a locally built APK on a fresh disposable Android emulator.

Only the new app in the specified emulator is touched. A second run requires
another fresh profile. This script never removes or clears application data.
"""
import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import time
import zlib

from PIL import Image, ImageChops, ImageFilter

TARGETS = {
    "native": ("dev.inkmosphere", ".PaperActivity"),
    "web": ("dev.inkmosphere.project", "dev.inkmosphere.ProjectActivity"),
}


def focused(kind, description):
    name, activity = TARGETS[kind]
    full = name + activity if activity.startswith(".") else activity
    component = re.search(r"mCurrentFocus=Window\{[^}]*? u0 ([^ }]+)", description)
    return component is not None and component[1] in {name + "/" + activity, name + "/" + full}


def silhouette(path):
    image = Image.open(path).convert("L")
    w,h = image.size
    area = image.crop((w//10, h//5, 9*w//10, 4*h//5))
    stroke = area.point(lambda v: 255 if v < 112 else 0)
    box = stroke.getbbox()
    assert box is not None
    shape = stroke.crop(box)
    assert shape.width >= w * .45 and shape.height >= h * .14, (shape.size, image.size)
    return shape


def compare(output):
    # Both editions center the ink on reopen. Compare in local coordinates
    # and allow subpixel rasterization to move an edge by one screen pixel.
    before, after = [silhouette(output / (label + ".png")) for label in ("drawn", "reopened")]
    assert abs(before.width-after.width) <= 2 and abs(before.height-after.height) <= 2
    for src, dest in ((before, after), (after, before)):
        grown = dest.filter(ImageFilter.MaxFilter(3))
        assert ImageChops.subtract(src, grown).getbbox() is None
    print(f"PASS saved stroke after centering, {before.width}×{before.height} pixels", flush=True)


def run(opts):
    name, activity = TARGETS[opts.kind]
    if not re.fullmatch(r"emulator-[0-9]+", opts.serial):
        raise SystemExit("Choose a new disposable AVD by its emulator-NNNN serial")
    opts.output.mkdir(parents=True, exist_ok=False)

    def adb(*args, timeout=160, check=True):
        # Slow software emulators may take longer to install the offline
        # speech assets than to boot. Honor the requested wait here too.
        result = subprocess.run(["adb", "-s", opts.serial, *args], timeout=max(timeout, opts.timeout),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if check and result.returncode:
            raise RuntimeError(f"adb {args[0]} failed: {result.stdout[:2048]!r}")
        return result.stdout

    def shell(*args):
        return adb("shell", *args).decode().strip()

    def launch():
        out = shell("am", "start", "-W", "-n", name + "/" + activity)
        assert "Error" not in out, out
        print(out, flush=True)

    def require_focus():
        # A WebView can paint its background, then lose its renderer. Never
        # send the test gesture to the Activity underneath or compare its ink.
        focus = shell("dumpsys window displays | grep mCurrentFocus= || true")
        if not focused(opts.kind, focus):
            raise AssertionError(f"Expected {name}/{activity} in the foreground. Found {focus!r}")

    def journal():
        return adb("exec-out", "run-as", name, "cat", "no_backup/drawing.paper")

    def swipe(w, h):
        left, top, right, bottom = w//4, h//3, 3*w//4, h//2
        # The older 'input swipe' command can send an untyped pointer.
        # Use the emulator's virtual touchscreen, device 0, on Android 11.
        # Leave the application's accepted pen and finger types unchanged.
        api = int(shell("getprop", "ro.build.version.sdk"))
        require_focus()
        if api > 30:
            shell("input", "swipe", str(left), str(top), str(right), str(bottom), "900")
            return

        def touch(x, y, pressed):
            result = adb("emu", "event", "mouse", str(x), str(y), "0", str(pressed))
            assert b"OK" in result, result

        try:
            for step in range(19):
                touch(left + (right-left)*step//18, top + (bottom-top)*step//18, 1)
                time.sleep(.32)
        finally:
            touch(right, bottom, 0)
        print("PASS injected virtual touchscreen stroke", flush=True)

    def screen(label, marked):
        end = time.monotonic() + opts.timeout
        while True:
            data = adb("exec-out", "screencap", "-p")
            (opts.output / (label + ".png")).write_bytes(data)
            image = Image.open(BytesIO(data)).convert("RGB")
            w, h = image.size
            # Keep the system bars and gesture area outside the comparison.
            area = image.crop((w//10, h//5, 9*w//10, 4*h//5))
            colors = area.getcolors(area.width*area.height)
            paper = sum(n for n,(r,g,b) in colors if abs(253-r)+abs(252-g)+abs(248-b) <= 5)
            ink = sum(n for n,(r,g,b) in colors if r < 100 and g < 110 and b < 125)
            # An emulator can still be painting the last few input samples.
            # Wait for the full extent before saving the comparison frame.
            ready = ink == 0
            if marked:
                box = area.convert("L").point(lambda v: 255 if v < 112 else 0).getbbox()
                ready = ink > w//3 and box and box[2]-box[0] >= w*.45 and box[3]-box[1] >= h*.14
            if paper > .9 * area.width * area.height and ready:
                if marked:
                    require_focus()
                print(f"PASS {label} at {w}×{h}, {ink} dark pixels", flush=True)
                return w,h
            if time.monotonic() >= end:
                raise AssertionError((label, w, h, paper, ink))
            time.sleep(.4)

    assert shell("getprop", "ro.kernel.qemu") == "1"
    # The boot property survives a restart of the Android system server.
    # Check both services and require a successful listing before installing.
    end = time.monotonic() + opts.timeout
    while True:
        ready = shell("getprop", "sys.boot_completed") == "1"
        if ready and adb("shell", "am", "get-started-user-state", "0", check=False).strip() == b"RUNNING_UNLOCKED":
            packages = shell("pm", "list", "packages").splitlines()
            if "package:android" in packages:
                assert "package:" + name not in packages, "Use a fresh AVD"
                break
        if time.monotonic() >= end:
            raise TimeoutError("Android package manager is not ready")
        time.sleep(3)
    result = adb("install", "-t", str(opts.apk.resolve(strict=True)), timeout=600)
    assert b"Success" in result, result
    print("PASS installed", name, flush=True)
    shell("input", "keyevent", "KEYCODE_WAKEUP")
    shell("wm", "dismiss-keyguard")
    launch()
    w,h = screen("blank", False)
    # Give a local WebView time to finish compiling the embedded module.
    if opts.kind == "web":
        time.sleep(opts.start_delay)
    swipe(w, h)
    screen("drawn", True)
    if opts.kind == "native":
        saved = journal()
        head = b"Digital Paper 1\t"
        assert saved.startswith(head) and saved.endswith(b"\n")
        (row,) = saved[len(head):].splitlines()
        crc, body = row.split(b"\t")
        assert int(crc) == zlib.crc32(body)
        e = json.loads(body)
        assert e["base"] == 0 and e["change"]["kind"] == "draw"
        points = e["change"]["points"]
        assert len(points) >= 2 and points[0][0] < points[-1][0]
        print(f"PASS one checksummed event, {len(points)} points", flush=True)
    shell("am", "force-stop", name)
    launch()
    screen("reopened", True)
    compare(opts.output)
    if opts.kind == "native":
        assert journal() == saved
    shell("am", "force-stop", name)
    print("PASS drawing recovered after process restart", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("serial")
    p.add_argument("kind", choices=TARGETS)
    p.add_argument("apk", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--timeout", type=int, default=120, help="wait in seconds for boot, frames and slow ADB calls")
    p.add_argument("--start-delay", type=int, default=5)
    run(p.parse_args())
