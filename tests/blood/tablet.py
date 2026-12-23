"""Send tablet-v2 events over a private Wayland socket to the actual GTK executable.

This small test compositor implements the subset needed to map a single GTK
window. It discards paint buffers and checks the committed journal, so the
test needs neither a display nor an input device.
"""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import select
import socket
import struct
import subprocess
import tempfile
import time

from desktop import events, KEY, Peer
from voice import PHRASE, microphone

GLOBALS = {
    "wl_compositor": 4, "wl_shm": 1, "wl_subcompositor": 1,
    "xdg_wm_base": 1, "wl_output": 2, "wl_data_device_manager": 3,
    "wl_seat": 5, "zwp_tablet_manager_v2": 1,
}
TABLET, PEN, ERASER = range(0xff000000, 0xff000003)
WORD = struct.Struct("=I")
LAYOUT = b"""xkb_keymap {
    xkb_keycodes { include "evdev" };
    xkb_types { include "complete" };
    xkb_compatibility { include "complete" };
    xkb_symbols { include "pc+us" };
};
"""


def encode(value):
    if isinstance(value, int):
        return WORD.pack(value & 0xffffffff)
    if isinstance(value, str):
        value = value.encode() + b"\0"
    return WORD.pack(len(value)) + value + b"\0" * (-len(value) % 4)


class Compositor:
    def __init__(self, client):
        self.client = client
        self.types = {1: "wl_display"}
        self.read = b""
        self.buffers = {}
        self.callbacks = {}
        self.surface = self.shell = self.toplevel = self.output = self.mouse = None
        self.keyboard = self.touch = None
        self.mapped = self.configured = False
        self.serial = 0

    def send(self, obj, op, *args):
        data = b"".join(map(encode, args))
        self.client.sendall(struct.pack("=II", obj, (8 + len(data)) << 16 | op) + data)

    def stamp(self):
        self.serial += 1
        return self.serial

    def done(self, callback):
        self.send(callback, 0, int(time.monotonic()*1000))
        self.send(1, 1, callback)  # wl_display.delete_id

    def bind(self, obj, interface):
        self.types[obj] = interface
        if interface == "wl_shm":
            for fmt in (0, 1):  # ARGB8888, XRGB8888
                self.send(obj, 0, fmt)
        elif interface == "wl_output":
            self.output = obj
            self.send(obj, 0, 0, 0, 320, 240, 0, "test", "headless", 0)
            self.send(obj, 1, 3, 1024, 768, 60000)
            self.send(obj, 3, 1)
            self.send(obj, 2)
        elif interface == "wl_seat":
            self.send(obj, 1, "seat0")
            self.send(obj, 0, 7)  # pointer, keyboard and touch
        elif interface == "zwp_tablet_seat_v2":
            self.send(obj, 0, TABLET)
            self.send(TABLET, 0, "Wacom Intuos Pro")
            self.send(TABLET, 1, 0x056a, 0x0357)
            self.send(TABLET, 3)
            for tool, kind in [(PEN, 0x140), (ERASER, 0x141)]:
                self.send(obj, 1, tool)
                self.send(tool, 0, kind)
                self.send(tool, 1, 0, 17)
                self.send(tool, 2, 0, 0x802 if tool == PEN else 0x80a)
                self.send(tool, 3, 2)  # pressure
                self.send(tool, 4)

    def request(self, obj, op, body):
        name = self.types.get(obj)
        new = WORD.unpack_from(body)[0] if body else None
        if name == "wl_display":
            if op == 0:
                self.done(new)
            elif op == 1:
                self.bind(new, "wl_registry")
                for idx, (interface, version) in enumerate(GLOBALS.items(), 1):
                    self.send(new, 0, idx, interface, version)
        elif name == "wl_registry":
            self.bind(WORD.unpack(body[-4:])[0], list(GLOBALS)[new-1])
        elif name == "wl_compositor":
            self.bind(new, "wl_surface" if op == 0 else "wl_region")
        elif name == "wl_seat" and op == 0:
            self.mouse = new
            self.bind(new, "wl_pointer")
        elif name == "wl_seat" and op == 1:
            self.keyboard = new
            self.bind(new, "wl_keyboard")
            layout = subprocess.check_output(["xkbcomp", "-w", "0", "-xkb", "-", "-"], input=LAYOUT) + b"\0"
            with tempfile.TemporaryFile() as fd:
                fd.write(layout)
                fd.seek(0)
                keymap = struct.pack("=IIII", new, 16 << 16, 1, len(layout))
                fds = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, encode(fd.fileno()))]
                assert self.client.sendmsg([keymap], fds) == len(keymap)
            self.send(new, 5, 25, 400)
        elif name == "wl_seat" and op == 2:
            self.touch = new
            self.bind(new, "wl_touch")
        elif name == "zwp_tablet_manager_v2" and op == 0:
            self.bind(new, "zwp_tablet_seat_v2")
        elif name == "xdg_wm_base" and op == 2:
            self.shell, self.surface = struct.unpack("=II", body)
            self.bind(new, "xdg_surface")
        elif name == "xdg_surface" and op == 1:
            self.toplevel = new
            self.bind(new, "xdg_toplevel")
        elif name == "wl_surface":
            if op == 1:
                self.buffers[obj] = new
            elif op == 3:
                self.callbacks.setdefault(obj, []).append(new)
            elif op == 6:
                self.commit(obj)

    def commit(self, obj):
        if obj == self.surface and self.toplevel and not self.configured:
            self.send(obj, 0, self.output)
            # Activated and fullscreen. No compositor- or theme-dependent
            # client decorations between the surface and the drawing area.
            self.send(self.toplevel, 0, 1024, 768, encode(4) + encode(2))
            self.send(self.shell, 0, self.stamp())
            self.configured = True
        if buf := self.buffers.pop(obj, None):
            self.send(buf, 0)  # release
            if obj == self.surface and not self.mapped:
                self.mapped = True
                self.send(self.keyboard, 1, self.stamp(), obj, b"")
                self.send(self.keyboard, 4, self.stamp(), 0, 0, 0, 0)
        for cb in self.callbacks.pop(obj, []):
            self.done(cb)

    def pump(self, seconds=.035, until=None):
        limit = time.monotonic() + seconds
        while time.monotonic() < limit:
            if until and until():
                return
            if not select.select([self.client], [], [], .01)[0]:
                continue
            # No need for the shared memory handles. A plain recv discards them.
            chunk = self.client.recv(65536)
            assert chunk, "Wayland client exited"
            self.read += chunk
            while len(self.read) >= 8:
                obj, message = struct.unpack_from("=II", self.read)
                length, op = message >> 16, message & 0xffff
                assert length >= 8 and length % 4 == 0
                if len(self.read) < length:
                    break
                self.request(obj, op, self.read[8:length])
                self.read = self.read[length:]
        if until:
            assert until(), "Wayland client timeout"

    def key(self, code, shift=False):
        if shift:
            self.send(self.keyboard, 4, self.stamp(), 1, 0, 0, 0)
        for down in (1, 0):
            self.send(self.keyboard, 3, self.stamp(), int(time.monotonic()*1000), code, down)
            self.pump()
        if shift:
            self.send(self.keyboard, 4, self.stamp(), 0, 0, 0, 0)
            self.pump()

    def finger(self, action, index, x=0, y=0):
        now = int(time.monotonic()*1000)
        if action == "down":
            self.send(self.touch, 0, self.stamp(), now, self.surface, index, x*256, y*256)
        if action == "up":
            self.send(self.touch, 1, self.stamp(), now, index)
        if action == "move":
            self.send(self.touch, 2, now, index, x*256, y*256)
        if action == "cancel":
            self.send(self.touch, 4)
        self.send(self.touch, 3)
        self.pump()

    def click(self, x, y, dx):
        ptr = self.mouse
        self.send(ptr, 0, self.stamp(), self.surface, x*256, y*256)
        self.send(ptr, 5)
        self.pump()
        self.send(ptr, 3, self.stamp(), int(time.monotonic()*1000), 0x110, 1)
        self.send(ptr, 5)
        self.pump()
        self.send(ptr, 2, int(time.monotonic()*1000), (x+dx)*256, y*256)
        self.send(ptr, 5)
        self.pump()
        self.send(ptr, 3, self.stamp(), int(time.monotonic()*1000), 0x110, 0)
        self.send(ptr, 5)
        self.pump()
        self.send(ptr, 1, self.stamp(), self.surface)
        self.send(ptr, 5)
        self.pump()

    def frame(self, tool, *actions):
        for action in actions:
            if action == "in":
                self.send(tool, 6, self.stamp(), TABLET, self.surface)
            elif action == "out":
                self.send(tool, 7)
            elif action == "down":
                self.send(tool, 8, self.stamp())
            elif action == "up":
                self.send(tool, 9)
            elif isinstance(action, int):
                self.send(tool, 17, self.stamp(), abs(action), int(action > 0))
            else:
                self.send(tool, 10, action[0]*256, action[1]*256)
        self.send(tool, 18, int(time.monotonic()*1000))
        self.pump()


@contextmanager
def run(exe):
    with tempfile.TemporaryDirectory() as tmp:
        mic, _, _ = microphone(Path(tmp))
        flag = mic.parent / "recording"
        env = dict(HOME=tmp, XDG_RUNTIME_DIR=tmp, XDG_DATA_HOME=tmp, XDG_CONFIG_HOME=tmp,
                   TMPDIR=tmp, PATH=tmp + os.pathsep + os.environ["PATH"], GDK_BACKEND="wayland", NO_AT_BRIDGE="1",
                   XDG_SESSION_TYPE="wayland", GSETTINGS_BACKEND="memory")
        if "WAYLAND_DEBUG" in os.environ:
            env["WAYLAND_DEBUG"] = os.environ["WAYLAND_DEBUG"]
        user, server = socket.socketpair()
        env["WAYLAND_SOCKET"] = str(user.fileno())
        with server, user, subprocess.Popen([exe, "--conversation", "--paper-key", KEY],
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            pass_fds=(user.fileno(),), env=env) as proc:
            user.close()
            display = Compositor(server)
            peer = Peer(proc)
            journal = Path(tmp) / "digital-paper/linked" / KEY / "page.paper"
            try:
                display.pump(10, lambda: display.mapped and journal.exists())
                peer.read("ready")
                yield display, journal, peer, flag
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=5)


def verify(exe):
    with run(exe) as (display, path, peer, flag):
        display.frame(PEN, "in", (200, 310))
        display.frame(PEN, "down")
        display.frame(PEN, (310, 350))
        display.frame(PEN, (410, 390))
        display.frame(PEN, "up")
        display.frame(PEN, "out")
        display.frame(PEN, "in", (270, 487), "down")
        display.frame(PEN, "up", "out")
        display.frame(ERASER, "in", (310, 350), "down")
        display.frame(ERASER, "up", "out")
        display.frame(PEN, "in", (240, 340))
        display.frame(PEN, 331)
        display.frame(PEN, (320, 400))
        display.frame(PEN, -331)
        display.frame(PEN, (270, 487), "down")
        display.frame(PEN, "up", "out")
        display.pump(.25)
        assert [e["change"] for e in events(path)] == [
            {"kind": "draw", "points": [[200, 310], [310, 350], [410, 390]]},
            {"kind": "draw", "points": [[270, 487]]},
            {"kind": "erase", "stroke_id": 1},
            {"kind": "draw", "points": [[190, 427]]},
        ], events(path)
        print("PASS Wayland pen stroke, single-frame tap, eraser, hover pan and world coordinates")
        display.frame(PEN, "in", (480, 400), "down")
        display.click(480, 400, 50)
        display.frame(PEN, (540, 420))
        display.frame(PEN, "up", "out")
        display.click(280, 360, 120)
        display.pump(.2)
        assert [e["change"] for e in events(path)[4:]] == [
            {"kind": "draw", "points": [[400, 340], [460, 360]]},
            {"kind": "draw", "points": [[200, 300], [320, 300]]},
        ]
        print("PASS emulated pointer cannot end a pen gesture, mouse works after proximity out")
        display.frame(PEN, "in", (450, 320), "down")
        display.frame(PEN, (470, 340))
        display.key(1)  # Escape
        display.frame(PEN, "up", "out")
        display.frame(PEN, "in", (405, 360))
        display.key(35, shift=True)  # Shortcuts
        display.frame(PEN, "out")
        display.click(390, 340, 85)
        display.key(35, shift=True)
        display.click(420, 380, 75)
        display.pump(.12)
        assert [e["change"] for e in events(path)[6:]] == [
            {"kind": "draw", "points": [[340, 320], [415, 320]]},
        ], events(path)[6:]
        print("PASS Escape cancels ink, leaving proximity under Help restores the mouse")
        display.finger("down", 0, 350, 270)
        display.finger("move", 0, 410, 300)
        display.finger("up", 0)
        display.finger("down", 0, 370, 280)
        display.finger("move", 0, 410, 300)
        display.finger("cancel", 0)
        display.finger("down", 0, 370, 280)
        display.finger("down", 1, 510, 270)
        display.finger("move", 1, 550, 270)
        display.finger("up", 1)
        display.finger("up", 0)
        display.pump(.15)
        assert [e["change"] for e in events(path)[7:]] == [
            {"kind": "draw", "points": [[270, 210], [330, 240]]},
        ], events(path)[7:]
        print("PASS one touch draws once, cancel and pinch leave the journal alone")
        display.frame(PEN, "in", (405, 360))
        display.frame(PEN, 332)
        display.pump(5, flag.exists)
        display.frame(PEN, -332, "out")
        display.pump(2)
        peer.quiet()
        flag.unlink()
        display.frame(PEN, "in", (405, 360))
        display.frame(PEN, 332)
        display.pump(5, flag.exists)
        display.frame(PEN, -332)
        display.pump(10, lambda: not peer.lines.empty())
        key = peer.read("offer")["id"]
        peer.send(kind="claim", id=key)
        frame = peer.read("prompt")
        assert frame["voice"] == PHRASE and frame["scope"] == "sheet" and frame["png"]
        peer.send(kind="queued", id=key)
        peer.quiet()
        print("PASS synthetic pen release interrupted, deliberate release offered one voice and picture")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    verify(parser.parse_args().exe.resolve())
