"""Replay synthetic input on a private X server and check the real OpenCode host.

Usage from the checkout: python3 -B proofs/opencode/replay.py PACKAGE TOOLS OUTPUT
See CONNECT.md for the two test dependencies to install under TOOLS.
"""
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
INK = HERE.parents[1] / "android/verification/architecture.txt"


def launch(package, tools, out):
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
        return sp.call(["xvfb-run", "-a", "-s", "-screen 0 1024x720x24 -nolisten tcp -noreset",
                        sys.executable, "-B", "-u", str(Path(__file__).resolve()), "--private",
                        package, tools, out], cwd=home / "project", env=env, stdin=sp.DEVNULL)


def verify(package, tools, out):
    from PIL import Image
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

    def pan():
        for _ in range(2):
            drag([(136 + round(678*i/20), 510) for i in range(21)], 2)
        wait()

    def key(name):
        code = d.keysym_to_keycode(XK.string_to_keysym(name))
        xtest.fake_input(d, X.KeyPress, code)
        wait(.05)
        xtest.fake_input(d, X.KeyRelease, code)
        wait()

    def canvas():
        data = root.get_image(0, 0, 1024, 720, X.ZPixmap, 0xffffffff).data
        return Image.frombytes("RGB", (1024, 720), data, "raw", "BGRX")

    def count():
        return log.read_text().count("Shared ")

    def ready(stage):
        for line in host.stdout:
            if line.startswith("READY "):
                assert line.strip() == "READY " + stage
                return
            print(line.rstrip())
        raise RuntimeError("OpenCode check ended before " + stage)

    def proceed(stage):
        print(stage, file=host.stdin, flush=True)

    def share(label, total):
        drag([(926, 632)], 3)
        wait()
        assert count() == total and len(list(home.glob("inkmosphere-*/snapshot.json"))) == 1
        proceed(label)
        ready("withdraw-" + label)
        # The two clients could agree on the same wrong result. Compare every
        # point with the original input too. Only the first nine paths lie
        # inside the selected Client box, and none cross this rectangle.
        actual = json.loads((out / (label + ".json")).read_text())
        left, top, paths = (45, 177, 47) if label == "whole" else (46, 178, 9)
        expected = [{"id": i + 1, "points": [[x + 1356 - left, y - top] for x, y in path]}
                    for i, path in enumerate(strokes[:paths])]
        assert actual["strokes"] == expected
        print("PASS", label, sum(len(s["points"]) for s in expected), "original points matched")
        key("Escape")
        assert not list(home.glob("inkmosphere-*/snapshot.json"))
        proceed("withdraw-" + label)

    def timeout(*_):
        raise TimeoutError("OpenCode transport replay timed out")

    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(150)
    host = sp.Popen(["node", home / "check.mjs", package, tools / "node_modules/.bin/mcporter", out],
                    stdin=sp.PIPE, stdout=sp.PIPE, text=True)
    app = None
    try:
        ready("whole")
        with log.open("wb") as terminal:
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
        blank = canvas()
        sp.run(["xclip", "-in", "-selection", "clipboard"], input=b"unchanged", check=True,
               stdout=sp.DEVNULL, stderr=sp.DEVNULL)
        pan()
        strokes = []
        for line in INK.read_text().splitlines():
            coords = list(map(int, line.split()))
            points = list(zip(coords[::2], coords[1::2], strict=True))
            drag(points)
            strokes.append([[x - 1356, y] for x, y in points])
        wait(2.2)
        original = page.read_bytes()
        rows = original.removeprefix(b"Digital Paper 1\t").splitlines()
        assert len(strokes) == 47
        assert [json.loads(r.split(b"\t", 1)[1])["change"]["points"] for r in rows] == strokes
        picture = canvas()
        picture.save(out / "canvas.png")
        key("Home")
        assert canvas().tobytes() == blank.tobytes() != picture.tobytes()
        assert count() == 0 and not list(home.glob("inkmosphere-*/snapshot.json"))
        assert sp.check_output(["xclip", "-out", "-selection", "clipboard"], timeout=4) == b"unchanged"
        print("PASS 47 simulated strokes beyond the viewport, pause and reset produced zero shares")
        share("whole", 1)
        ready("region")
        pan()
        assert canvas().tobytes() == picture.tobytes()
        key("r")
        drag([(926, 632)], 3)
        wait()
        assert count() == 1 and not list(home.glob("inkmosphere-*/snapshot.json"))
        key("r")
        drag([(46 + round(246*i/22), 178 + round(140*i/22)) for i in range(23)])
        share("region", 2)
        host.stdin.close()
        for line in host.stdout:
            print(line.rstrip())
        assert host.wait(timeout=15) == 0
        close = protocol.event.ClientMessage(window=window.id, client_type=d.intern_atom("WM_PROTOCOLS"),
            data=(32, [d.intern_atom("WM_DELETE_WINDOW"), X.CurrentTime, 0, 0, 0]))
        window.send_event(close, event_mask=X.NoEventMask)
        d.flush()
        assert app.wait(timeout=12) == 0
        assert page.read_bytes() == original and count() == 2
        print("PASS two deliberate shares, incomplete region refused, journal unchanged, app and SDK exited")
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
    if sys.argv[1:2] == ["--private"]:
        verify(*map(Path, sys.argv[2:]))
    else:
        sys.exit(launch(*(Path(p).resolve() for p in sys.argv[1:])))
