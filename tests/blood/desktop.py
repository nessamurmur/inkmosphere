import argparse
import base64
from contextlib import contextmanager
from io import BytesIO
import json
import os
from pathlib import Path
import queue
import signal
import subprocess
import sys
import tempfile
import threading
import time

from PIL import Image
from Xlib import X, XK, display, protocol
from Xlib.error import BadWindow
from Xlib.ext import xtest

from sheet import records

KEY = "b" * 64
CTRL, SHIFT = "Control_L", "Shift_L"


def wait_for(check, label, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(0.035)
    raise AssertionError("timeout waiting for " + label)


def events(path):
    return records(path.read_bytes(), growing=True) if path.exists() else []


def expect(path, count, kind):
    records = wait_for(lambda: events(path) if len(events(path)) >= count else None, f"{count} {kind}")
    assert len(records) == count and records[-1]["change"]["kind"] == kind, records
    return records[-1]["change"]


class Peer:
    def __init__(self, proc):
        self.proc = proc
        self.lines = queue.Queue()
        self.n = 0

        def read():
            for line in proc.stdout:
                self.lines.put(line)
            self.lines.put(None)

        self.reader = threading.Thread(target=read, daemon=True)
        self.reader.start()

    def send(self, **packet):
        self.proc.stdin.write(json.dumps(packet).encode()+b"\n")
        self.proc.stdin.flush()

    def read(self, kind=None):
        try:
            line = self.lines.get(timeout=10)
        except queue.Empty:
            raise AssertionError(f"no reply, expected {kind}") from None
        assert line is not None, ("unexpected EOF", self.proc.poll())
        msg = json.loads(line)
        if kind:
            assert msg.get("kind") == kind, str(msg)[:180]
        return msg

    def quiet(self):
        time.sleep(0.18)
        assert self.lines.empty(), f"spurious receipt or disclosure {self.lines.get()}"

    def request(self, method, **params):
        self.n += 1
        self.send(jsonrpc="2.0", id=self.n, method=method, params=params)
        reply = self.read()
        assert reply["id"] == self.n and "result" in reply, str(reply)[:200]
        return reply["result"]

    def tool(self, tool, **arguments):
        return self.request("tools/call", name=tool, arguments=arguments)


@contextmanager
def running(exe, env, *args, **options):
    proc = subprocess.Popen([exe, *args], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            start_new_session=True, **options)
    peer = Peer(proc)
    try:
        yield peer
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=0.6)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=5)
        finally:
            peer.reader.join()
            proc.stdout.close()


@contextmanager
def launch(exe, env, *args, **options):
    with running(exe, env, *args, **options) as peer:
        yield peer
    unread = peer.lines.get_nowait()
    assert unread is None, ("unread output", unread)


class Screen:
    def __init__(self, address, frames):
        self.display = display.Display(address)
        self.root = self.display.screen().root
        self.frames = frames

    def find(self, title):
        name_atom = self.display.intern_atom("_NET_WM_NAME")
        for w in self.root.query_tree().children:
            try:
                if w.get_attributes().map_state != X.IsViewable:
                    continue
                text = w.get_full_property(name_atom, X.AnyPropertyType)
                name = text.value.decode() if text else w.get_wm_name()
                if name == title and w.get_geometry().width >= 480:
                    return w
            except BadWindow:
                continue

    def focus(self, title="Inkmosphere"):
        self.window = wait_for(lambda: self.find(title), title, 15)
        self.window.set_input_focus(X.RevertToParent, X.CurrentTime)
        self.display.sync()
        origin = self.root.translate_coords(self.window, 0, 0)
        self.x, self.y = origin.x, origin.y
        self.move((250, 300))
        time.sleep(0.35)

    def close(self):
        msg = protocol.event.ClientMessage(
            window=self.window, client_type=self.display.intern_atom("WM_PROTOCOLS"),
            data=(32, [self.display.intern_atom("WM_DELETE_WINDOW"), 0, 0, 0, 0]))
        self.window.send_event(msg)
        self.display.sync()
        time.sleep(0.18)

    def fire(self, kind, value):
        xtest.fake_input(self.display, kind, value)
        self.display.sync()
        time.sleep(0.025)

    def key(self, name, pressed=True):
        code = self.display.keysym_to_keycode(XK.string_to_keysym(name))
        assert code, name
        self.fire(X.KeyPress if pressed else X.KeyRelease, code)

    def press(self, *keys):
        for name in keys:
            self.key(name)
        for name in reversed(keys):
            self.key(name, False)
        time.sleep(0.075)

    def move(self, point):
        x, y = point
        xtest.fake_input(self.display, X.MotionNotify, x=self.x+x, y=self.y+y)
        self.display.sync()
        time.sleep(0.032)

    def drag(self, *points, button=1):
        self.move(points[0])
        self.fire(X.ButtonPress, button)
        for p in points[1:]:
            self.move(p)
        self.fire(X.ButtonRelease, button)
        time.sleep(0.09)

    def panel(self, name):
        def expected():
            current = self.frame(None)
            return (current.getpixel((40, 40))[0] < 244) == bool(name)

        wait_for(expected, name or "return to drawing", timeout=20)
        if name:
            return self.frame(name)

    def frame(self, name):
        size = self.window.get_geometry()
        raw = self.window.get_image(0, 0, size.width, size.height, X.ZPixmap, 0xffffffff)
        im = Image.frombytes("RGB", (size.width, size.height), raw.data, "raw", "BGRX")
        return self.capture(name, im)

    def painted(self, name, *, paper, ink=None):
        def ready():
            image = self.frame(None)
            if image.getpixel(paper)[0] < 245:
                return None
            if ink is not None and image.getpixel(ink)[0] >= 100:
                return None
            return image

        return self.capture(name, wait_for(ready, "painted " + name))

    def capture(self, name, im):
        if self.frames and name:
            self.frames.mkdir(exist_ok=True, parents=True)
            im.save(self.frames / (name + ".png"))
        return im


def check_saved(folder):
    for path in (folder, *folder.rglob("*")) if folder.exists() else ():
        if path != folder/"pan-button":
            assert not path.stat().st_mode & 0o077, f"other users can read {path}"
        if path.suffix == ".paper":
            records(path.read_bytes())


@contextmanager
def isolated(frames):
    os.umask(0o022)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        data = root/"digital-paper"
        env = {**os.environ, "TMPDIR": tmp, "HOME": tmp, "XDG_DATA_HOME": tmp,
               "XDG_CONFIG_HOME": str(root/"config"), "XDG_RUNTIME_DIR": tmp,
               "GDK_BACKEND": "x11", "NO_AT_BRIDGE": "1"}
        for k in ["DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET", "DBUS_SESSION_BUS_ADDRESS", "XAUTHORITY"]:
            env.pop(k, None)
        with subprocess.Popen(["Xvfb", "-displayfd", "1", "-screen", "0", "1280x900x24",
                               "-nolisten", "tcp", "-noreset"], env=env, stdout=subprocess.PIPE) as x:
            try:
                number = x.stdout.readline().decode().strip()
                assert number.isdigit()
                env["DISPLAY"] = ":" + number
                screen = Screen(env["DISPLAY"], frames)
                try:
                    yield env, data, screen
                except BaseException:
                    if hasattr(screen, "window") and frames:
                        try:
                            screen.frame("failure")
                        except Exception:
                            pass
                    raise
                finally:
                    screen.display.close()
            finally:
                x.terminate()
        check_saved(data)


def png(data):
    raw = base64.b64decode(data, validate=True)
    assert raw.startswith(b"\x89PNG\r\n\x1a\n")
    return Image.open(BytesIO(raw)).convert("RGB")


def disappearing_window(ui):
    from unittest.mock import patch

    def opened():
        window = ui.root.create_window(0, 0, 500, 32, 0, X.CopyFromParent)
        window.set_wm_name("Paper")
        window.map()
        return window

    previous, current = opened(), opened()
    snapshot = ui.root.query_tree()
    assert snapshot.children.index(previous) < snapshot.children.index(current)
    previous.destroy()
    with patch.object(ui.root, "query_tree", return_value=snapshot):
        assert ui.find("Paper") == current
        current.destroy()
        assert ui.find("Paper") is None
    print("PASS window search skips a closed paper and still requires a live match", flush=True)


def late_output():
    script = "import sys; print('{}', flush=True); sys.stdin.read(); print('private drawing', flush=True)"
    for ending in ("", "; import signal; signal.pause()"):
        try:
            with launch(sys.executable, os.environ, "-c", script+ending) as app:
                app.read()
                app.quiet()
        except AssertionError as error:
            assert "private drawing" in str(error), error
        else:
            raise AssertionError("output at shutdown went unnoticed")
    print("PASS output at shutdown fails the test, whether the app exits or has to be stopped", flush=True)


def drawing(exe, env, root, ui):
    page = root/"page.paper"

    def check_ink(label):
        ui.painted(label, paper=(240, 280), ink=(240, 250))

    with launch(exe,env) as app:
        ui.focus()
        assert not events(page)
        ui.painted("blank", paper=(240, 250))
        ui.drag((120,250), (200,250), (360,250))
        path = expect(page,1,"draw")["points"]
        assert path[0] == [120,250] and path[-1] == [360,250], path
        check_ink("drawing")
        ui.drag((240,250), button=4)
        ui.painted("wheel-up", paper=(240,280), ink=(105,250))
        ui.drag((240,250), button=5)
        ui.painted("wheel-down", paper=(105,250), ink=(240,250))
        ui.press("f")
        ui.painted("centered", paper=(240,250), ink=(512,360))
        ui.press("Home")
        ui.painted("home", paper=(512,360), ink=(240,250))
        ui.key(SHIFT)
        ui.drag((225,250))
        ui.key(SHIFT,False)
        assert expect(page,2,"erase")["stroke_id"] == 1
        ui.press(CTRL,"z")
        assert expect(page,3,"undo_ink")["edit"] == 2
        ui.press(CTRL,SHIFT,"z")
        assert expect(page,4,"redo")["edit"] == 2
        ui.press(CTRL,"z")
        expect(page,5,"undo_ink")
        ui.drag((500,450),(550,480),button=2)
        ui.drag((200,400),(210,400))
        assert expect(page,6,"draw")["points"][0] == [150,370]
        ui.press("Home")
        ui.press(SHIFT,"h")
        ui.panel("help")
        ui.press("Escape")
        ui.panel(None)
        ui.press(CTRL,"o")
        ui.panel("papers")
        ui.press("Escape")
        ui.panel(None)
        ui.close()
        assert app.proc.wait(timeout=6) == 0
    with launch(exe,env) as app:
        ui.focus()
        check_ink("reopened")
        ui.press(CTRL,"z")
        assert expect(page,7,"undo_ink")["edit"] == 6
        ui.close()
        assert app.proc.wait(timeout=6) == 0
    print("PASS blank, draw, zoom, center, erase, undo, redo, pan, reopen and undo across restart", flush=True)


def linked(exe, env, root, ui):
    page = root/"linked"/KEY/"page.paper"
    with launch(exe,env,"mcp") as mcp, launch(exe,env,"--conversation","--paper-key",KEY) as app:
        mcp.request("initialize",protocolVersion="2025-06-18")
        assert app.read("ready") == {"kind":"ready"}
        ui.focus()
        blank = ui.frame(None).tobytes()
        ui.press(SHIFT,"h")
        wait_for(lambda: ui.frame(None).tobytes() != blank,"Help over a linked paper")
        help_open = ui.frame(None).tobytes()
        ui.drag((230,435))
        ui.press(SHIFT,"h")
        wait_for(lambda: ui.frame(None).tobytes() != help_open,"Help to close")
        assert ui.frame(None).tobytes() == blank, "Cancel in Help left a notice"
        ui.drag((120,240), (380,240))
        ui.drag((630,350),(670,350))
        expect(page,2,"draw")
        ui.press("r")
        ui.drag((160,180),(320,300))
        ui.frame("region")
        app.quiet()
        ui.press(CTRL,"Return")
        offered = app.read("offer")
        assert set(offered) == {"kind","id"}
        first = offered["id"]
        app.send(kind="claim",id="foreign")
        app.quiet()
        ui.press("Escape")
        assert app.read("cancel")["id"] == first
        app.send(kind="claim",id=first)
        app.quiet()
        assert mcp.tool("read_sheet",share_id=first)["isError"]
        ui.press(CTRL,"Return")
        token = app.read("offer")["id"]
        assert token != first
        app.send(kind="claim",id=token)
        prompt = app.read("prompt")
        assert prompt["id"] == token and prompt["scope"] == "region" and prompt["voice"] == ""
        image = png(prompt["png"])
        assert image.size == (320,240)
        assert image.getpixel((50,120))[0] < 110 and image.getpixel((50,20)) == (255,255,255)
        app.send(kind="claim",id=token)
        app.send(kind="queued",id=token)
        app.quiet()
        result = mcp.tool("read_sheet",share_id=token)
        info = result["structuredContent"]
        assert result["content"][1]["data"] == prompt["png"]
        assert info["revision"] == 2 and info["scope"] == "region" and info["paths"] == 1
        ink = mcp.tool("read_ink",share_id=token)["structuredContent"]
        assert set(ink) == {"revision","scope","size","strokes"} and ink["size"] == [160,120]
        assert ink["strokes"] == [{"id":1,"points":[[0,60],[160,60]]}], ink
        args = dict(share_id=token,read_id=info["read_id"],revision=2,points=[[10,20],[110,40]])
        for bad in [dict(read_id="foreign"),dict(revision=1),dict(keep=True),dict(points=[[0,0],[161,1]])]:
            assert mcp.tool("propose_ink",**(args|bad))["isError"]
        assert not mcp.tool("propose_ink",**args)["isError"]
        assert app.read("cancel")["id"] == token
        time.sleep(0.2)
        ui.frame("preview")
        assert len(events(page)) == 2
        ui.press(CTRL,"k")
        assert expect(page,3,"draw")["points"] == [[170,200],[270,220]]
        ui.press(CTRL,"k")
        assert len(events(page)) == 3
        assert mcp.tool("read_sheet",share_id=token)["isError"]
        ui.press(CTRL,"z")
        assert expect(page,4,"undo_ink")["edit"] == 3
        ui.press("Escape")
        ui.press("l")
        ui.drag((90,200),(410,200),(410,275),(90,275),(90,200))
        ui.drag((180,345),(200,325),(220,345))
        ui.frame("note")
        ui.press(CTRL,"Return")
        token = app.read("offer")["id"]
        app.send(kind="claim",id=token)
        assert app.read("prompt")["scope"] == "line"
        app.send(kind="queued",id=token)
        line = mcp.tool("read_sheet",share_id=token)["structuredContent"]
        assert line["stroke_id"] == 1 and line["revision"] == 4 and line["scope"] == "line"
        assert mcp.tool("read_ink",share_id=token)["isError"]
        assert not mcp.tool("propose_edit",share_id=token,read_id=line["read_id"],
                            revision=4,stroke_id=1,action="animate_arrow_right")["isError"]
        assert app.read("cancel")["id"] == token
        assert len(events(page)) == 4
        time.sleep(0.2)
        ui.frame("motion")
        ui.press(CTRL,"k")
        assert expect(page,5,"animate_arrow_right")["stroke_id"] == 1
        ui.press(CTRL,"z")
        assert expect(page,6,"undo")["animation"] == 5
        ui.close()
        assert app.proc.wait(timeout=6) == 0
    print("PASS claim, withdrawal, private crop, MCP read, preview, Keep, line motion and Undo", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("exe",type=Path)
    parser.add_argument("--frames", type=Path)
    args = parser.parse_args()
    late_output()
    with isolated(args.frames) as resources:
        disappearing_window(resources[2])
        drawing(args.exe.resolve(), *resources)
        linked(args.exe.resolve(), *resources)
