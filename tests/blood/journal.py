"""Alternate real writers on one journal, then exercise crash and import boundaries."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import zlib

from desktop import CTRL, SHIFT, events, expect, isolated, launch, wait_for
from session import close


def refused(exe, env, path):
    original = path.read_bytes()
    result = subprocess.run([exe, "--chat", path], env=env, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=12)
    assert result.returncode == 1 and result.stderr, (result.returncode, result.stderr[:200])
    assert path.read_bytes() == original, "refusing a file must not modify it"


def encode(event):
    data = json.dumps(event, separators=(",", ":")).encode()
    return str(zlib.crc32(data)).encode()+b"\t"+data+b"\n"


def cross_open(exe, reference, env, root, ui):
    def recovered(name):
        # Stroke 1 survives both operations. Use its apex and the paper
        # above it to establish readiness independently of stroke 4.
        return ui.painted(name, paper=(235, 144), ink=(235, 160))

    page = root.parent/"round trip.paper"
    with launch(reference, env, "--chat", page) as first:
        ui.focus()
        ui.drag((80, 235), (235, 160), (360, 235))
        ui.drag((100, 415), (220, 440))
        expect(page, 2, "draw")
        refused(exe, env, page)
        original = page.read_bytes()
        close(first, ui)
    with launch(exe, env, "--chat", page) as second:
        ui.focus()
        refused(reference, env, page)
        assert page.read_bytes() == original
        ui.press(CTRL, "z")
        assert expect(page, 3, "undo_ink")["edit"] == 2
        ui.drag((50, 310), (90, 340))
        expect(page, 4, "draw")
        ui.key(SHIFT)
        ui.drag((90, 340))
        ui.key(SHIFT, False)
        assert expect(page, 5, "erase")["stroke_id"] == 4
        os.kill(second.proc.pid, signal.SIGKILL)
        assert second.proc.wait(timeout=4) == -signal.SIGKILL
        wait_for(lambda: not ui.find("Inkmosphere"), "stopped process")
    prefix = page.read_bytes()
    assert prefix.startswith(original)
    with page.open("ab") as file:
        file.write(b'1000\t{"interrupted')
    with launch(exe, env, "--chat", page) as recovery:
        ui.focus()
        assert page.read_bytes() == prefix
        ui.press(CTRL, "z")
        assert expect(page, 6, "undo_ink")["edit"] == 5
        close(recovery, ui)
    with launch(reference, env, "--chat", page) as last:
        ui.focus()
        assert recovered("roundtrip").getpixel((70, 325))[0] < 110
        ui.press(CTRL, SHIFT, "z")
        assert expect(page, 7, "redo")["edit"] == 5
        close(last, ui)
    with launch(exe, env, "--chat", page) as last:
        ui.focus()
        assert recovered("back-again").getpixel((70, 325))[0] > 244
        close(last, ui)
    assert page.read_bytes().startswith(prefix)
    print("PASS alternating writers, exclusive file locks, SIGKILL recovery, prefix preservation, Undo and Redo", flush=True)
    return page


def malformed(exe, env, root, page):
    path = root.parent/"damage.paper"
    prefix = page.read_bytes()
    first = events(page)[0]
    damage = [b"Digital Paper 2\t", b"Digital", prefix+b"\n", prefix+b"000009\t{}\n",
              prefix+encode(first), prefix+encode(first | {"id": "late", "base": 5}),
              prefix+encode(first | {"id": "bad", "base": 7, "change": {"kind": "erase", "stroke_id": 998}}),
              prefix+b"4"*1048576, prefix+b"4278190080\t\xff\n", prefix+b"invalid\nunfinished"]
    for data in damage:
        path.write_bytes(data)
        refused(exe, env, path)
    link = root.parent/"link.paper"
    link.symlink_to(page)
    refused(exe, env, link)
    assert page.read_bytes() == prefix
    print("PASS damaged records, stale edits and symlinks refused without modification", flush=True)


def legacy(exe, env, root, ui, page):
    old = Path(env["XDG_CONFIG_HOME"])/"Inkmosphere/sheets/page.paper"
    old.parent.mkdir(parents=True)
    old.write_bytes(page.read_bytes())
    old.chmod(0o644)  # Source permissions must never carry over.
    with launch(exe, env) as app:
        ui.focus()
        dest = root/"page.paper"
        assert dest.read_bytes() == old.read_bytes()
        assert not os.path.samefile(dest, old)
        assert dest.stat().st_mode & 0o077 == 0
        ui.drag((270, 70), (420, 70))
        expect(dest, 8, "draw")
        assert old.read_bytes() == page.read_bytes()
        close(app, ui)
    with launch(exe, env) as app:
        ui.focus()
        expect(dest, 8, "draw")
        close(app, ui)
    print("PASS legacy XDG import is private, independent and never replaces an existing paper", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--frames", type=Path)
    args = parser.parse_args()
    exe = args.exe.resolve()
    with isolated(args.frames) as (env, root, ui):
        page = cross_open(exe, (args.reference or exe).resolve(), env, root, ui)
        malformed(exe, env, root, page)
        legacy(exe, env, root, ui, page)
