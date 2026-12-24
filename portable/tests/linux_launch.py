"""Launch --sample through xdg-open and drive actual X11 windows with XTest.

Run with an absolute package path and a new evidence directory. A private
Xvfb, profile, clipboard and home are always created by the outer command.
"""
from contextlib import contextmanager
from pathlib import Path
import argparse
import errno
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time


@contextmanager
def private_home():
    name = tempfile.mkdtemp(prefix="paper-launch-")
    try:
        yield name
    finally:
        # A failed assertion can leave Chromium finishing a profile write
        # after Xvfb exits. Only retry a directory that changed underneath us.
        deadline = time.monotonic() + 3
        while True:
            try:
                shutil.rmtree(name)
                break
            except OSError as exc:
                if exc.errno != errno.ENOTEMPTY or time.monotonic() >= deadline:
                    raise
                time.sleep(.05)


def launch(args):
    args.output.mkdir(exist_ok=False)
    with private_home() as name:
        home = Path(name)
        env = {k:os.environ[k] for k in ("PATH","LANG","PYTHONPATH") if k in os.environ}
        env.update(HOME=name, TMPDIR=name, XDG_CURRENT_DESKTOP="X-Generic")
        for key in ("CONFIG_HOME","DATA_HOME","CACHE_HOME","STATE_HOME","RUNTIME_DIR"):
            (home/key).mkdir(mode=0o700)
            env["XDG_"+key] = str(home/key)
        # xdg-open looks up a system .desktop handler before $BROWSER.
        # Restrict discovery to this fixture so the intended profile, app
        # window and startup flags are actually used.
        env.update(XDG_DATA_DIRS=env["XDG_DATA_HOME"], XDG_CONFIG_DIRS=env["XDG_CONFIG_HOME"])
        browser = shutil.which(os.environ.get("INK_CHROMIUM") or "chromium")
        if not browser:
            raise SystemExit("Set INK_CHROMIUM to the browser executable")
        env["BROWSER"] = (browser + " --no-first-run --no-default-browser-check "
                          "--disable-background-networking --disable-sync --window-position=0,0 "
                          "--window-size=1024,720 --user-data-dir="+str(home/"browser")+" --app=%s")
        subprocess.run(["xvfb-run","-a","-s","-screen 0 1024x720x24 -nolisten tcp -noreset",
                        sys.executable,"-Bu",Path(__file__).resolve(),args.package.resolve(),
                        args.output.resolve(),"--private"], cwd=home, env=env, check=True)


def visible_windows(root, name_atom):
    from Xlib import X, error
    windows, paper = [], []
    for child in root.query_tree().children:
        try:
            if child.get_attributes().map_state != X.IsViewable:
                continue
            title = child.get_full_property(name_atom, X.AnyPropertyType)
        except error.BadWindow:
            # A short-lived Chromium startup window can disappear after
            # query_tree. Keep looking for the actual mapped sheet.
            continue
        windows.append(child)
        if title and b"Paper ready" in title.value:
            paper.append(child)
    return windows, paper


def sample_frame(pixels):
    """Return the arrow's location only on a fully painted sample page."""
    from PIL import ImageChops

    counts = {color: n for n, color in pixels.getcolors(65536) or ()}
    if counts.get((253, 252, 248), 0) < pixels.width * pixels.height // 2:
        return None
    if counts.get((32, 45, 59), 0) < 3000:
        return None
    if counts.get((13, 117, 108), 0) < 8:
        return "still"
    mask = None
    for channel, value in zip(pixels.split(), (13, 117, 108)):
        part = channel.point(lambda c: 255 if c == value else 0)
        mask = ImageChops.darker(mask, part) if mask is not None else part
    return mask.getbbox()


def matches_frame(state, playing, previous):
    if playing:
        return isinstance(state, tuple) and state != previous
    return state == "still"


def verify(args):
    from PIL import Image
    from Xlib import X, XK, display, protocol
    from Xlib.ext import xtest
    assert Path(os.environ["XAUTHORITY"]).is_relative_to(Path(os.environ["HOME"]))
    d = display.Display()
    root = d.screen().root
    assert not root.query_tree().children
    book = Path(os.environ["XDG_CONFIG_HOME"])/"Inkmosphere/sheets/sample.paper"
    assert not book.exists()

    def key(name, pressed):
        code = d.keysym_to_keycode(XK.string_to_keysym(name))
        assert code
        xtest.fake_input(d, X.KeyPress if pressed else X.KeyRelease, code)
        d.sync()
        time.sleep(.04)

    def press(*keys):
        for k in keys:
            key(k, True)
        for k in reversed(keys):
            key(k, False)
        time.sleep(.3)

    def screenshot(name, *, playing=False, previous=None):
        # The journal can finish loading before Chromium paints its canvas.
        # Require visible ink, then two distinct positions of the teal arrow.
        until = time.monotonic() + 8
        while True:
            r = root.get_image(0, 0, 1024, 720, X.ZPixmap, 0xffffffff)
            pixels = Image.frombytes("RGB", (1024, 720), r.data, "raw", "BGRX")
            state = sample_frame(pixels)
            if matches_frame(state, playing, previous):
                pixels.save(args.output/name)
                return state
            if time.monotonic() >= until:
                pixels.save(args.output/("timeout-" + name))
                raise AssertionError(f"Missing {name}, observed {state}, previous {previous}")
            time.sleep(.04)

    def clipboard():
        return subprocess.check_output(["xclip","-selection","clipboard","-out","-target","UTF8_STRING"],
                                       timeout=5).decode()

    app = subprocess.Popen(["./inkmosphere","--sample"], cwd=args.package,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        name_atom = d.intern_atom("_NET_WM_NAME")
        for _ in range(360):
            assert app.poll() is None
            windows, paper = visible_windows(root, name_atom)
            if len(paper)==1 and book.is_file():
                break
            if len(windows)==1 and book.is_file() and book.read_bytes().count(b"\n")==44:
                paper=windows
                break
            time.sleep(.08)
        else:
            raise AssertionError(f"Launcher did not finish. Windows {len(windows)}, sample present {book.exists()}")
        window, = paper
        assert (Path.home()/"browser/Default").is_dir(), "Unexpected browser profile"
        window.set_input_focus(X.RevertToParent, X.CurrentTime)
        d.sync()
        seed = book.read_bytes()
        assert seed.count(b"\n")==44
        screenshot("start.png")
        subprocess.run(["xclip","-selection","clipboard","-in"],input=b"sentinel",
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5,check=True)
        press("x")
        press("space")
        first = screenshot("motion.png", playing=True)
        second = screenshot("next.png", playing=True, previous=first)
        press("space")
        screenshot("stopped.png")
        print("PASS painted sample, moving arrow in two positions and stopped playback", first, second)
        assert clipboard() == "sentinel"
        press("Control_L", "Return")
        until = time.monotonic() + 5
        text = clipboard()
        while text == "sentinel" and time.monotonic() < until:
            time.sleep(.04)
            text = clipboard()
        uid, = re.findall(r"share_id=([0-9a-f-]{36})", text)
        payload = {"id":1,"jsonrpc":"2.0","method":"tools/call","params":{
            "name":"read_sheet","arguments":{"share_id":uid}}}
        def read():
            res=subprocess.check_output(["./inkmosphere","mcp"],cwd=args.package,
                input=(json.dumps(payload)+"\n").encode(),timeout=5)
            return json.loads(res)["result"]
        assert read()["structuredContent"]["paths"]==44 and book.read_bytes()==seed
        print("PASS first extraction, xdg-open, sandboxed Chromium window, XTest playback and clipboard, real MCP")
        window.send_event(protocol.event.ClientMessage(window=window.id,
            client_type=d.intern_atom("WM_PROTOCOLS"),data=(32,[d.intern_atom("WM_DELETE_WINDOW"),X.CurrentTime,0,0,0])))
        d.sync()
        time.sleep(.6)
        assert read()["isError"], "Share still available after closing the window"
        assert app.wait(timeout=18)==0
        assert read()["isError"]
        print("PASS closing the app window stopped the launcher and the share became unavailable")
    finally:
        if app.poll() is None:
            app.terminate()
            app.wait(timeout=5)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("package",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--private",action="store_true",help=argparse.SUPPRESS)
    args=parser.parse_args()
    verify(args) if args.private else launch(args)
