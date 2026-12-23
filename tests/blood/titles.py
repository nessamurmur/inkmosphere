"""Use the native title editor through an isolated X server and verify the actual saved files."""
import argparse
from pathlib import Path
import subprocess

from Xlib import X, XK
from Xlib.ext import xtest

from desktop import CTRL, SHIFT, events, expect, isolated, launch, wait_for
from session import clipboard, close


def rapid(ui, *keys):
    for key in keys:
        chord = key if isinstance(key, tuple) else (key,)
        codes = [ui.display.keysym_to_keycode(XK.string_to_keysym(name)) for name in chord]
        assert all(codes)
        for phase in (X.KeyPress, X.KeyRelease):
            for code in codes if phase == X.KeyPress else reversed(codes):
                xtest.fake_input(ui.display, phase, code)
    ui.display.sync()


def paste(ui, env, value):
    atom = ui.display.intern_atom("CLIPBOARD")
    previous = ui.display.get_selection_owner(atom)
    with subprocess.Popen(["xclip", "-selection", "clipboard", "-in", "-quiet"],
                          env=env, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL) as holder:
        try:
            holder.stdin.write(value.encode())
            holder.stdin.close()
            wait_for(lambda: ui.display.get_selection_owner(atom) not in (previous, X.NONE), "clipboard owner")
            assert clipboard(ui).decode() == value
            ui.press(CTRL, "v")
            ui.press(CTRL, "a")
            ui.press(CTRL, "c")
            assert clipboard(ui).decode() == value
        finally:
            if holder.poll() is None:
                holder.terminate()


def verify(exe, env, root, ui):
    with launch(exe, env) as app:
        ui.focus()
        ui.drag((130, 290), (240, 270))
        original = root / "page.paper"
        expect(original, 1, "draw")
        ui.press(CTRL, "o")
        ui.panel("editing")
        rapid(ui, "w", "r", "d", "Left", "Left", "o", "End", "s", "Home", "Delete", "w")
        ui.press(CTRL, "a")
        ui.press(CTRL, "c")
        assert clipboard(ui).decode() == "words"
        ui.press(CTRL, "x")
        ui.press(CTRL, "v")
        ui.press(SHIFT, "Left")
        ui.press("BackSpace")
        ui.press(CTRL, "Return")
        ui.focus("word · Inkmosphere")
        copy = root / "named/word.paper"
        assert copy.read_bytes() == original.read_bytes()

        ui.press(CTRL, "o")
        ui.panel("paste")
        title = "Fiche · Café 日本語"
        paste(ui, env, title)
        ui.press("Return")
        ui.focus(title + " · Inkmosphere")
        page = root / "named" / (title + ".paper")
        assert page.is_file() and not events(page)
        ui.drag((60, 80), (100, 125))
        expect(page, 1, "draw")

        ui.press(CTRL, "o")
        ui.panel("keyboard")
        rapid(ui, "Down", "Down", "n", "e", "w", "Return")
        ui.focus("new · Inkmosphere")
        new = root / "named/new.paper"
        assert new.is_file() and not events(new)
        assert set(new.parent.glob("*.paper")) == {copy, page, new}
        assert copy.read_bytes() == original.read_bytes()
        rapid(ui, (CTRL, "o"), "b", "u", "r", "s", "t", "Return")
        ui.focus("burst · Inkmosphere")
        assert (new.parent / "burst.paper").is_file()

        # A short window can leave only one row. Follow the keyboard
        # selection with a click where the highlighted row is visible.
        ui.window.configure(width=480, height=344)
        ui.display.sync()
        ui.press(CTRL, "o")
        ui.press("Down")
        ui.press("Down")

        def highlighted():
            pic = ui.frame(None)
            return sum(pic.getpixel((400, y)) == (242, 243, 238) for y in range(264, 304)) >= 32

        ui.frame("short")
        wait_for(highlighted, "one complete selected row", timeout=3)
        ui.drag((100, 285))
        ui.focus(title + " · Inkmosphere")
        ui.window.configure(width=480, height=320)
        ui.display.sync()
        ui.press(CTRL, "o")
        rapid(ui, "w", "o", "r", "d")
        ui.press(CTRL, "Return")

        def duplicate_warning():
            line = ui.frame(None).crop((42, 192, 430, 215))
            colors = line.getcolors(line.width * line.height)
            return sum(n for n, (r, g, b) in colors if r > g + 45 and r > b + 45) > 50

        wait_for(duplicate_warning, "warning before overwriting an existing name")
        ui.frame("duplicate")
        assert copy.read_bytes() == original.read_bytes()
        ui.drag((390, 168))
        ui.focus("word · Inkmosphere")
        close(app, ui)
    print("PASS title editing, Unicode clipboard, Save a copy, rapid submit and compact window navigation")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path)
    parser.add_argument("--frames", type=Path)
    args = parser.parse_args()
    with isolated(args.frames) as fixture:
        verify(args.exe.resolve(), *fixture)
