"""Replay synthetic input on a private X server and check the real OpenCode host.

Usage from the checkout: python3 -B proofs/opencode/replay.py PACKAGE TOOLS OUTPUT [--distant | --race]
See CONNECT.md for the two test dependencies to install under TOOLS.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess as sp
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
INK = HERE.parents[1] / "examples/workflow.txt"


def launch(package, tools, out, variant):
    assert (package / "inkmosphere").is_file() and (package / "opencode/index.js").is_file()
    assert (tools / "node_modules/@opencode/sdk").is_dir()
    assert (tools / "node_modules/.bin/mcporter").is_file()
    out.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix="ink-opencode-") as root:
        home = Path(root)
        (home / "project").mkdir()
        (home / "node_modules").symlink_to(tools / "node_modules", target_is_directory=True)
        shutil.copyfile(HERE / "check.mjs", home / "check.mjs")
        env = {k: os.environ[k] for k in ("PATH", "LANG", "PYTHONPATH") if k in os.environ}
        env.update(HOME=root, TMPDIR=root, OPENCODE_DISABLE_AUTOUPDATE="1", OPENCODE_DISABLE_MODELS_FETCH="1")
        for key in ("CONFIG_HOME", "DATA_HOME", "CACHE_HOME", "STATE_HOME", "RUNTIME_DIR"):
            path = home / key
            path.mkdir(mode=0o700)
            env["XDG_" + key] = str(path)
        flags = ["--" + variant] if variant else []
        return sp.call(["xvfb-run", "-a", "-s", "-screen 0 1024x720x24 -nolisten tcp -noreset",
                        sys.executable, "-B", "-u", str(Path(__file__).resolve()), "--private",
                        package, tools, out, *flags], cwd=home / "project", env=env, stdin=sp.DEVNULL)


def verify(package, tools, out, variant):
    from PIL import Image, ImageChops
    from Xlib import X, XK, display, protocol
    from Xlib.ext import xtest
    home = Path(os.environ["HOME"])
    assert Path.cwd() == home / "project" and Path(os.environ["TMPDIR"]) == home
    assert Path(os.environ["XAUTHORITY"]).is_relative_to(home)
    d = display.Display()
    root = d.screen().root
    assert not root.query_tree().children
    page = home / "Synthetic drawing.paper"
    log = home / "terminal"

    def wait(seconds=.25):
        d.sync()
        time.sleep(seconds)

    def drag(points, button=1):
        xtest.fake_input(d, X.MotionNotify, x=points[0][0], y=points[0][1])
        wait(.03)
        xtest.fake_input(d, X.ButtonPress, button)
        wait(.025)
        for x, y in points[1:]:
            xtest.fake_input(d, X.MotionNotify, x=x, y=y)
            wait(.01)
        wait(.03)
        xtest.fake_input(d, X.ButtonRelease, button)
        wait(.055)

    def pan(steps=2, distance=678):
        start = 136 if distance > 0 else 900
        for _ in range(steps):
            drag([(start + round(distance*i/20), 510) for i in range(21)], 2)
        wait()

    def press(name, down):
        code = d.keysym_to_keycode(XK.string_to_keysym(name))
        xtest.fake_input(d, X.KeyPress if down else X.KeyRelease, code)
        wait(.05)

    def key(name, ctrl=False):
        if ctrl:
            press("Control_L", True)
        press(name, True)
        press(name, False)
        if ctrl:
            press("Control_L", False)
        wait()

    def canvas():
        data = root.get_image(0, 0, 1024, 720, X.ZPixmap, 0xffffffff).data
        return Image.frombytes("RGB", (1024, 720), data, "raw", "BGRX")

    def ink(frame):
        # The footer reports the active selection and whether a preview is pending.
        # All synthetic strokes and their test viewports are above this strip.
        return frame.crop((0, 0, 1024, 660))

    def count():
        return log.read_text().count("Copied MCP request")

    def ready(stage):
        for line in host.stdout:
            if line.startswith("READY "):
                assert line.strip() == "READY " + stage
                return
            print(line.rstrip())
        raise RuntimeError("OpenCode check ended before " + stage)

    def proceed(stage):
        print(stage, file=host.stdin, flush=True)

    def submit(label, total):
        key("Return", ctrl=True)
        wait()
        assert count() == total and len(list(home.glob("inkmosphere-*/snapshot.json"))) == 1
        proceed(label)

    def check_ink(label, left, top, ids):
        # Independently compare every point with the known world coordinates.
        actual = json.loads((out / (label + ".json")).read_text())
        expected = [{"id": i, "points": [[x - left, y - top] for x, y in strokes[i-1]]}
                    for i in ids]
        assert actual["strokes"] == expected
        print("PASS", label, sum(len(s["points"]) for s in expected), "original points matched")
        return actual

    def share(label, total, left, top, ids):
        submit(label, total)
        ready("withdraw-" + label)
        actual = check_ink(label, left, top, ids)
        if distant:
            with Image.open(out / (label + ".png")) as snapshot:
                rgb = snapshot.convert("RGB")
            ink = ImageChops.difference(rgb, Image.new("RGB", rgb.size, "white"))
            if label == "whole":
                assert rgb.size == (1600, 181)
                assert ink.crop((300, 0, 1300, 181)).getbbox() is None
                assert ink.crop((0, 0, 300, 181)).getbbox() and ink.crop((1300, 0, 1600, 181)).getbbox()
            else:
                # The crop has 28 units of padding. At 2x, the brush leaves 52 px on each edge.
                assert rgb.size == tuple(2 * n for n in actual["size"])
                assert ink.getbbox() == (52, 52, rgb.width - 52, rgb.height - 52)
            print("PASS", label, rgb.size, "PNG framing")
        key("Escape")
        assert not list(home.glob("inkmosphere-*/snapshot.json"))
        proceed("withdraw-" + label)

    def timeout(*_):
        raise TimeoutError("OpenCode transport replay timed out")

    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(150)
    distant = variant == "distant"
    host = sp.Popen(["node", home / "check.mjs", package, tools / "node_modules/.bin/mcporter", out, variant or "standard"],
                    stdin=sp.PIPE, stdout=sp.PIPE, text=True)
    app = None

    def open_app():
        nonlocal app
        with log.open("ab") as terminal:
            app = sp.Popen([package / "inkmosphere", "--chat", page], cwd=package,
                           stdout=terminal, stderr=sp.STDOUT)
        for _ in range(300):
            assert app.poll() is None, "The packaged app did not start"
            windows = [w for w in root.query_tree().children if w.get_wm_name() == "Inkmosphere"
                       and w.get_attributes().map_state == X.IsViewable]
            if windows:
                break
            wait(.05)
        window, = windows
        window.set_input_focus(X.RevertToParent, X.CurrentTime)
        wait(.6)
        return window

    def close_app():
        close = protocol.event.ClientMessage(window=window.id, client_type=d.intern_atom("WM_PROTOCOLS"),
            data=(32, [d.intern_atom("WM_DELETE_WINDOW"), X.CurrentTime, 0, 0, 0]))
        window.send_event(close, event_mask=X.NoEventMask)
        d.flush()
        assert app.wait(timeout=12) == 0
        wait()

    def draw(paths, dx, dy, offset):
        for path in paths:
            points = [(x + dx, y + dy) for x, y in path]
            drag(points)
            strokes.append([[x - offset, y] for x, y in points])
        wait()
        return canvas()

    def finish():
        host.stdin.close()
        for line in host.stdout:
            print(line.rstrip())
        assert host.wait(timeout=15) == 0
        close_app()

    def race(paths):
        def changed_only(a, b, area):
            assert a.size == b.size
            box = ImageChops.difference(ink(a.convert("RGB")), ink(b.convert("RGB"))).getbbox()
            assert box and box[0] >= area[0] and box[1] >= area[1] and box[2] <= area[2] and box[3] <= area[3], box

        def changes():
            lines = page.read_bytes().removeprefix(b"Digital Paper 1\t").splitlines()
            return [json.loads(line.split(b"\t", 1)[1])["change"] for line in lines]

        def request(region, line, total, ids):
            key("r")
            drag([(394, 175), (980, 571)])
            submit(region, total)
            ready(line)
            check_ink(region, 394, 175, ids)
            # Only the circled connector can request an edit. The region is independent of the line request.
            key("l")
            drag([(628, 250), (636, 215), (681, 207), (727, 215), (734, 250),
                  (726, 279), (682, 287), (636, 278), (628, 250)])
            drag([(650, 312), (674, 314), (709, 312), (697, 303), (709, 312), (697, 322)])
            submit(line, total + 1)

        # Trace the shaft and head together, as one editable API → Worker arrow.
        original = draw(paths[:18] + [paths[18] + paths[19]] + paths[20:], 0, 0, 0)
        original.save(out / "original.png")
        baseline = page.read_bytes()
        assert [c["points"] for c in changes()] == strokes and count() == 0
        request("before", "old", 1, range(12, 47))
        ready("correct")
        assert page.read_bytes() == baseline
        # Draw a rising route while the answer is pending, then erase the old shaft.
        draw([[(638, 262), (657, 243), (675, 230), (695, 226), (723, 226),
               (710, 216), (723, 226), (710, 236)]], 0, 0, 0)
        press("Shift_L", True)
        drag([(681, 253)])
        press("Shift_L", False)
        wait()
        corrected = canvas()
        changed_only(original, corrected, (630, 210, 732, 270))
        corrected.save(out / "corrected.png")
        saved = page.read_bytes()
        assert saved.startswith(baseline)
        assert changes()[46:] == [{"kind": "draw", "points": strokes[46]}, {"kind": "erase", "stroke_id": 19}]
        assert count() == 2 and not list(home.glob("inkmosphere-*/snapshot.json"))
        proceed("correct")
        ready("after")
        key("k", ctrl=True)
        assert "Preview only" not in log.read_text() and page.read_bytes() == saved
        unchanged = canvas()
        assert unchanged.tobytes() == corrected.tobytes()
        unchanged.save(out / "late.png")
        print("PASS stale Keep is inert, correction preserved, no automatic replacement share")
        request("after", "fresh", 3, [i for i in range(12, 48) if i != 19])
        ready("reviewed")
        wait()
        assert page.read_bytes() == saved and log.read_text().count("Preview only") == 1
        with Image.open(out / "before.png") as before, Image.open(out / "after.png") as after:
            # Same area as the paper check, translated and rendered at twice the resolution.
            changed_only(before, after, (472, 70, 676, 190))
        preview = canvas()
        changed_only(corrected, preview, (625, 202, 738, 328))
        preview.save(out / "preview.png")
        key("k", ctrl=True)
        assert page.read_bytes().startswith(saved)
        assert changes()[48:] == [{"kind": "animate_arrow_right", "stroke_id": 47}]
        changed_only(corrected, canvas(), (630, 203, 732, 270))
        key("z", ctrl=True)
        assert changes()[49:] == [{"kind": "undo", "animation": 49}]
        restored = canvas()
        assert restored.tobytes() == corrected.tobytes() and count() == 4
        restored.save(out / "undo.png")
        proceed("reviewed")
        finish()
        assert not list(home.glob("inkmosphere-*/snapshot.json"))
        print("PASS preview wrote nothing, explicit Keep touched only stroke 47, Undo restored corrected ink")

    try:
        ready("before" if variant == "race" else "whole")
        window = open_app()
        blank = canvas()
        sp.run(["xclip", "-in", "-selection", "clipboard"], input=b"unchanged", check=True,
               stdout=sp.DEVNULL, stderr=sp.DEVNULL)
        paths, strokes = [], []
        for line in INK.read_text().splitlines():
            coords = list(map(int, line.split()))
            paths.append(list(zip(coords[::2], coords[1::2], strict=True)))
        if variant == "race":
            return race(paths)
        if distant:
            # Client → API to the left of Home. API → Worker and the note to the right.
            pan(2, 720)
            left = draw(paths[:18], 170, 80, 1440)
            left.save(out / "left.png")
            pan(4, -720)
            assert canvas().tobytes() == blank.tobytes()
            draw(paths[11:30], -180, 20, -1440)
            picture = draw(paths[30:], -180, 20, -1440)
        else:
            pan()
            picture = draw(paths, 0, 0, 1356)
        wait(2.2)
        original = page.read_bytes()
        rows = original.removeprefix(b"Digital Paper 1\t").splitlines()
        assert len(strokes) == (54 if distant else 47)
        assert [json.loads(r.split(b"\t", 1)[1])["change"]["points"] for r in rows] == strokes
        picture.save(out / "canvas.png")
        key("Home")
        assert canvas().tobytes() == blank.tobytes() != picture.tobytes()
        assert count() == 0 and not list(home.glob("inkmosphere-*/snapshot.json"))
        assert sp.check_output(["xclip", "-out", "-selection", "clipboard"], timeout=4) == b"unchanged"
        print("PASS", len(strokes), "simulated strokes beyond the viewport, pause and reset produced zero shares")
        if distant:
            key("f")
            overview = canvas()
            overview.save(out / "fit.png")
            key("Home")
            share("whole", 1, -1225, 197, range(1, 55))
        else:
            share("whole", 1, 45 - 1356, 177, range(1, 48))
        ready("region")
        if distant:
            close_app()
            window = open_app()
            reopened = canvas()
            reopened.save(out / "reopened.png")
            assert page.read_bytes() == original
            key("f")
            assert canvas().tobytes() == overview.tobytes()
            key("Home")
            pan(2, -720)
        else:
            pan()
        assert canvas().tobytes() == picture.tobytes()
        key("r")
        key("Return", ctrl=True)
        wait()
        assert count() == 1 and not list(home.glob("inkmosphere-*/snapshot.json"))
        key("r")
        if distant:
            drag([(808, 597), (194, 187)])
            pan(4, 720)
            assert ink(canvas()).tobytes() == ink(left).tobytes()
            share("region", 2, 1440 + 194, 187, range(19, 55))
        else:
            drag([(46 + round(246*i/22), 178 + round(140*i/22)) for i in range(23)])
            share("region", 2, 46 - 1356, 178, range(1, 10))
        finish()
        assert page.read_bytes() == original and count() == 2
        print("PASS two deliberate shares, incomplete region refused, journal unchanged, app and SDK exited")
        if distant:
            shutil.copyfile(page, out / "distant.paper")
            assert reopened.tobytes() == overview.tobytes() != blank.tobytes(), "Reopened on empty space"
            print("PASS reopened at Fit, both distant views pixel-exact, selected region survived panning away")
    finally:
        signal.alarm(0)
        for process in (app, host):
            if process is not None and process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
        d.close()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("package", "tools", "output"):
        parser.add_argument(name, type=Path)
    group = parser.add_mutually_exclusive_group()
    for variant in ("distant", "race"):
        group.add_argument("--" + variant, action="store_const", dest="variant", const=variant)
    parser.add_argument("--private", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    run = verify if args.private else launch
    sys.exit(run(args.package.resolve(), args.tools.resolve(), args.output.resolve(), args.variant))
