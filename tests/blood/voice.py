"""Offline speech integration. Synthetic PCM, no microphone and no network."""
import argparse
import os
from pathlib import Path
import subprocess
import time

from Xlib import X

from desktop import CTRL, KEY, SHIFT, isolated, launch, wait_for
from session import clipboard, close

PHRASE = "one two three four five six seven eight nine"
RECORDER = """#!/usr/bin/env python3
import os, signal, sys
from pathlib import Path
assert sys.argv[1:] == ["--raw","--rate=16000","--channels=1","--format=s16","-"]
here = Path(__file__).parent
signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))
sys.stdout.buffer.write((here/"fixture").read_bytes())
sys.stdout.buffer.flush()
(here/"recording").touch()
if not (here/"interrupt").exists():
    signal.pause()
"""


def microphone(directory):
    mic = directory/"pw-record"
    mic.write_text(RECORDER)
    mic.chmod(0o700)
    audio = subprocess.check_output(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                                     "flite=text=" + PHRASE + ":voice=slt", "-ac", "1", "-ar", "16000",
                                     "-f", "s16le", "pipe:1"])
    sample = mic.parent/"fixture"
    sample.write_bytes(audio)
    return mic, sample, audio


def test(exe, env, root, ui):
    assert (exe.parent/"speech/model").is_dir(), "Install pinned offline speech next to the executable"
    mic, sample, audio = microphone(root.parent)
    flag = mic.parent/"recording"
    private = {**env, "PATH": str(mic.parent) + os.pathsep + env["PATH"]}

    def record(shift=True, pen=False):
        flag.unlink(missing_ok=True)
        if pen:
            ui.fire(X.ButtonPress, 3)
        else:
            if shift:
                ui.key(SHIFT)
            ui.key("v")
        wait_for(flag.exists, "recording")
        ui.frame("recording")

    with launch(exe, private, "--conversation", "--paper-key", KEY) as app:
        app.read("ready")
        ui.focus()
        ui.drag((200, 160), button=3)
        assert not flag.exists(), "A tap opened the microphone"
        record()
        ui.key(SHIFT, False)
        ui.key("v", False)
        app.quiet()
        record()
        ui.press("Escape")
        ui.key("v", False)
        ui.key(SHIFT, False)
        app.quiet()
        record()
        ui.root.set_input_focus(X.RevertToParent, X.CurrentTime)
        ui.display.sync()
        time.sleep(0.15)
        ui.key("v", False)
        ui.key(SHIFT, False)
        ui.focus()
        app.quiet()
        record()
        ui.key("v", False)
        ui.key(SHIFT, False)
        ui.press("Escape")
        time.sleep(0.9)
        app.quiet()

        # A child that unexpectedly closes its audio stream never authorizes a send.
        marker = mic.parent/"interrupt"
        marker.touch()
        record()
        time.sleep(0.18)
        ui.key("v", False)
        ui.key(SHIFT, False)
        app.quiet()
        marker.unlink()
        for data in [b"\x00"*400, audio[:999]]:
            sample.write_bytes(data)
            record()
            ui.key("v", False)
            ui.key(SHIFT, False)
            app.quiet()

        sample.write_bytes(audio)
        record(shift=False)
        ui.key("v", False)
        time.sleep(0.35)
        wait_for(lambda: ui.frame("decode").getpixel((400, 698))[0] < 248, "recognized note", timeout=12)
        ui.frame("private")
        app.quiet()
        ui.press(CTRL, SHIFT, "v")
        assert clipboard(ui).decode() == PHRASE
        app.quiet()
        ui.press(CTRL, "Return")
        token = app.read("offer")["id"]
        app.send(kind="claim", id=token)
        frame = app.read("prompt")
        assert frame["voice"] == PHRASE and frame["scope"] == "voice" and frame["png"] == ""
        app.send(kind="queued", id=token)
        assert app.read("cancel")["id"] == token
        app.quiet()
        ui.press(CTRL, "Return")
        app.quiet()
        ui.drag((90, 100), (220, 100))
        for pen in [False, True]:
            record(pen=pen)
            if pen:
                ui.fire(X.ButtonRelease, 3)
            else:
                ui.key("v", False)
                ui.key(SHIFT, False)
            token = app.read("offer")["id"]
            app.send(kind="claim", id=token)
            picture = app.read("prompt")
            assert picture["scope"] == "sheet" and picture["png"] and picture["voice"] == PHRASE
            app.send(kind="queued", id=token)
            app.quiet()
            ui.press("Escape")
            assert app.read("cancel")["id"] == token
        close(app, ui)
    print("PASS microphone interruptions, deliberate release, real offline Vosk, private note, voice-only, pen and picture")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path)
    parser.add_argument("--frames", type=Path)
    args = parser.parse_args()
    with isolated(args.frames) as fixture:
        test(args.exe.resolve(), *fixture)
