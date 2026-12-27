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

from desktop import events, KEY, launch
from voice import PHRASE, microphone

GLOBALS = {
    "wl_compositor": 4, "wl_shm": 1, "wl_subcompositor": 1,
    "xdg_wm_base": 1, "wl_output": 2, "wl_data_device_manager": 3,
    "wl_seat": 5, "zwp_tablet_manager_v2": 1,
}
EVENTS = {interface: names.split() for interface, names in {
    "wl_display": "error delete_id",
    "wl_callback": "done",
    "wl_registry": "global",
    "wl_shm": "format",
    "wl_buffer": "release",
    "wl_output": "geometry mode done scale",
    "wl_seat": "capabilities name",
    "wl_pointer": "enter leave motion button axis frame",
    "wl_keyboard": "keymap enter leave key modifiers repeat_info",
    "wl_touch": "down up motion frame cancel",
    "wl_surface": "enter",
    "xdg_surface": "configure",
    "xdg_toplevel": "configure",
    "zwp_tablet_seat_v2": "tablet_added tool_added",
    "zwp_tablet_v2": "name id path done",
    "zwp_tablet_tool_v2": "type hardware_serial hardware_id_wacom capability done removed proximity_in "
                          "proximity_out down up motion pressure distance tilt rotation slider wheel button frame",
}.items()}
ATTACH, FRAME, COMMIT = 1, 3, 6
DISPLAY = 1
TABLET, PEN, ERASER = range(0xff000000, 0xff000003)
ARGB8888, XRGB8888 = 0, 1
CURRENT, PREFERRED = 1, 2
POINTER, KEYBOARD, TOUCH = 1, 2, 4
PRESSURE = 2
FULLSCREEN, ACTIVATED = 2, 4
XKB_V1 = 1
SHIFT_MASK = 1
KEY_ESCAPE, KEY_H = 1, 35
LEFT_BUTTON, PAN_BUTTON, VOICE_BUTTON = 0x110, 0x14b, 0x14c
FIXED = 256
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
        self.types = {DISPLAY: "wl_display", TABLET: "zwp_tablet_v2",
                      PEN: "zwp_tablet_tool_v2", ERASER: "zwp_tablet_tool_v2"}
        self.read = self.unsent = b""
        self.buffers = {}
        self.callbacks = {}
        self.surface = self.shell = self.toplevel = self.output = self.mouse = None
        self.keyboard = self.touch = None
        self.mapped = self.configured = False
        self.serial = 0

    def packet(self, obj, event, *args):
        data = b"".join(map(encode, args))
        op = EVENTS[self.types[obj]].index(event)
        return struct.pack("=II", obj, (8 + len(data)) << 16 | op) + data

    def send(self, obj, event, *args):
        self.unsent += self.packet(obj, event, *args)

    def flush(self):
        self.client.sendall(self.unsent)
        self.unsent = b""

    def stamp(self):
        self.serial += 1
        return self.serial

    def done(self, callback):
        self.bind(callback, "wl_callback")
        self.send(callback, "done", int(time.monotonic()*1000))
        self.send(DISPLAY, "delete_id", callback)

    def bind(self, obj, interface):
        self.types[obj] = interface
        if interface == "wl_shm":
            for pixels in (ARGB8888, XRGB8888):
                self.send(obj, "format", pixels)
        elif interface == "wl_output":
            self.output = obj
            self.send(obj, "geometry", 0, 0, 320, 240, 0, "test", "headless", 0)
            self.send(obj, "mode", CURRENT | PREFERRED, 1024, 768, 60000)
            self.send(obj, "scale", 1)
            self.send(obj, "done")
        elif interface == "wl_seat":
            self.send(obj, "name", "seat0")
            self.send(obj, "capabilities", POINTER | KEYBOARD | TOUCH)
        elif interface == "zwp_tablet_seat_v2":
            self.send(obj, "tablet_added", TABLET)
            self.send(TABLET, "name", "Wacom Intuos Pro")
            self.send(TABLET, "id", 0x056a, 0x0357)
            self.send(TABLET, "done")
            for tool, kind in [(PEN, 0x140), (ERASER, 0x141)]:
                self.send(obj, "tool_added", tool)
                self.send(tool, "type", kind)
                self.send(tool, "hardware_serial", 0, 17)
                self.send(tool, "hardware_id_wacom", 0, 0x802 if tool == PEN else 0x80a)
                self.send(tool, "capability", PRESSURE)
                self.send(tool, "done")

    def request(self, obj, op, body):
        name = self.types.get(obj)
        new = WORD.unpack_from(body)[0] if body else None
        if name == "wl_display":
            if op == 0:
                self.done(new)
            elif op == 1:
                self.bind(new, "wl_registry")
                for idx, (interface, version) in enumerate(GLOBALS.items(), 1):
                    self.send(new, "global", idx, interface, version)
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
                keymap = self.packet(new, "keymap", XKB_V1, len(layout))
                self.flush()
                fds = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, encode(fd.fileno()))]
                assert self.client.sendmsg([keymap], fds) == len(keymap)
            self.send(new, "repeat_info", 25, 400)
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
            if op == ATTACH:
                self.buffers[obj] = new
                self.bind(new, "wl_buffer")
            elif op == FRAME:
                self.callbacks.setdefault(obj, []).append(new)
            elif op == COMMIT:
                self.commit(obj)

    def commit(self, obj):
        if obj == self.surface and self.toplevel and not self.configured:
            self.send(obj, "enter", self.output)
            self.send(self.toplevel, "configure", 1024, 768, encode(ACTIVATED) + encode(FULLSCREEN))
            self.send(self.shell, "configure", self.stamp())
            self.configured = True
        if buf := self.buffers.pop(obj, None):
            self.send(buf, "release")
            if obj == self.surface and not self.mapped:
                self.mapped = True
                self.send(self.keyboard, "enter", self.stamp(), obj, b"")
                self.send(self.keyboard, "modifiers", self.stamp(), 0, 0, 0, 0)
        for cb in self.callbacks.pop(obj, []):
            self.done(cb)

    def pump(self, seconds=.035, until=None):
        limit = time.monotonic() + seconds
        while time.monotonic() < limit:
            self.flush()
            if until and until():
                return
            if not select.select([self.client], [], [], .01)[0]:
                continue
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
            self.send(self.keyboard, "modifiers", self.stamp(), SHIFT_MASK, 0, 0, 0)
        for down in (1, 0):
            self.send(self.keyboard, "key", self.stamp(), int(time.monotonic()*1000), code, down)
            self.pump()
        if shift:
            self.send(self.keyboard, "modifiers", self.stamp(), 0, 0, 0, 0)
            self.pump()

    def shortcuts(self):
        self.key(KEY_H, shift=True)

    def finger(self, action, index, x=0, y=0):
        now = int(time.monotonic()*1000)
        if action == "down":
            self.send(self.touch, "down", self.stamp(), now, self.surface, index, x*FIXED, y*FIXED)
        if action == "up":
            self.send(self.touch, "up", self.stamp(), now, index)
        if action == "move":
            self.send(self.touch, "motion", now, index, x*FIXED, y*FIXED)
        if action == "cancel":
            self.send(self.touch, "cancel")
        self.send(self.touch, "frame")
        self.pump()

    def click(self, x, y, dx):
        ptr = self.mouse
        self.send(ptr, "enter", self.stamp(), self.surface, x*FIXED, y*FIXED)
        self.send(ptr, "frame")
        self.pump()
        self.send(ptr, "button", self.stamp(), int(time.monotonic()*1000), LEFT_BUTTON, 1)
        self.send(ptr, "frame")
        self.pump()
        self.send(ptr, "motion", int(time.monotonic()*1000), (x+dx)*FIXED, y*FIXED)
        self.send(ptr, "frame")
        self.pump()
        self.send(ptr, "button", self.stamp(), int(time.monotonic()*1000), LEFT_BUTTON, 0)
        self.send(ptr, "frame")
        self.pump()
        self.send(ptr, "leave", self.stamp(), self.surface)
        self.send(ptr, "frame")
        self.pump()

    def frame(self, tool, *actions):
        for action in actions:
            if action == "in":
                self.send(tool, "proximity_in", self.stamp(), TABLET, self.surface)
            elif action == "out":
                self.send(tool, "proximity_out")
            elif action == "down":
                self.send(tool, "down", self.stamp())
            elif action == "up":
                self.send(tool, "up")
            elif isinstance(action, int):
                self.send(tool, "button", self.stamp(), abs(action), int(action > 0))
            else:
                self.send(tool, "motion", action[0]*FIXED, action[1]*FIXED)
        self.send(tool, "frame", int(time.monotonic()*1000))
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
        with server, user, launch(exe, env, "--conversation", "--paper-key", KEY,
                                  pass_fds=(user.fileno(),)) as peer:
            user.close()
            display = Compositor(server)
            journal = Path(tmp) / "digital-paper/linked" / KEY / "page.paper"
            display.pump(10, lambda: display.mapped and journal.exists())
            peer.read("ready")
            yield display, journal, peer, flag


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
        display.frame(PEN, PAN_BUTTON)
        display.frame(PEN, (320, 400))
        display.frame(PEN, -PAN_BUTTON)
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
        display.key(KEY_ESCAPE)
        display.frame(PEN, "up", "out")
        display.frame(PEN, "in", (405, 360))
        display.shortcuts()
        display.frame(PEN, "out")
        display.click(390, 340, 85)
        display.shortcuts()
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
        display.frame(PEN, VOICE_BUTTON)
        display.pump(5, flag.exists)
        display.frame(PEN, -VOICE_BUTTON, "out")
        display.pump(2)
        peer.quiet()
        flag.unlink()
        display.frame(PEN, "in", (405, 360))
        display.frame(PEN, VOICE_BUTTON)
        display.pump(5, flag.exists)
        display.frame(PEN, -VOICE_BUTTON)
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
