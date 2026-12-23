"""Drive GTK's native Wayland backend inside a private nested Weston compositor."""
import argparse
from io import BytesIO
from pathlib import Path
import subprocess
import time

from PIL import Image
from Xlib import X

from desktop import CTRL, SHIFT, expect, isolated, launch, wait_for


def verify(exe, frames):
    with isolated(frames) as (env, root, ui):
        # Only Weston has access to the outer X display. Every app and the
        # clipboard reader have a fresh, private Wayland socket and no DISPLAY.
        name = "ink-test"
        socket = root.parent / name
        with subprocess.Popen(["weston", "--no-config", "--backend=x11", "--renderer=pixman",
                               "--shell=kiosk-shell.so", "--width=1024", "--height=768",
                               "--idle-time=0", "--socket="+name], env=env) as compositor:
            try:
                wait_for(socket.is_socket, "private Wayland socket")
                def output():
                    for win in ui.root.query_tree().children:
                        if win.get_attributes().map_state == X.IsViewable and win.get_geometry().width == 1024:
                            return win
                ui.window = wait_for(output, "Weston output")
                ui.window.set_input_focus(X.RevertToParent, X.CurrentTime)
                ui.display.sync()
                loc = ui.root.translate_coords(ui.window, 0, 0)
                ui.x, ui.y = loc.x, loc.y
                ui.move((630, 270))
                env.pop("DISPLAY")
                env.update(GDK_BACKEND="wayland", WAYLAND_DISPLAY=name, XDG_SESSION_TYPE="wayland")
                journal = root / "page.paper"
                with launch(exe, env):
                    wait_for(lambda: ui.frame("").getpixel((330, 410))[0] > 244 and journal.exists(), "Wayland paper")
                    ui.frame("before")
                    ui.drag((200, 410), (305, 410), (450, 410))
                    pts = expect(journal, 1, "draw")["points"]
                    assert pts[-1][0] - pts[0][0] == 250 and pts[0][1] == pts[-1][1], pts
                    wait_for(lambda: ui.frame("").getpixel((330, 410))[0] < 120, "rendered ink")
                    ui.frame("drawn")
                    ui.press(CTRL, SHIFT, "c")
                    data = subprocess.check_output(["wl-paste", "--type", "image/png", "--no-newline"],
                                                   timeout=10, env=env)
                    picture = Image.open(BytesIO(data))
                    assert picture.format == "PNG" and picture.width > picture.height
                    assert picture.convert("RGB").getextrema()[0][0] < 120
                    ui.press(CTRL, "z")
                    expect(journal, 2, "undo_ink")
                    wait_for(lambda: ui.frame("").getpixel((330, 410))[0] > 244, "undo")
                    ui.press(CTRL, SHIFT, "z")
                    expect(journal, 3, "redo")
                with launch(exe, env):
                    wait_for(lambda: ui.frame("").getpixel((330, 410))[0] < 120 and
                             ui.frame("").getpixel((330, 400))[0] > 244, "restored window")
                    time.sleep(.1)
                    ui.frame("reopened")
                    expect(journal, 3, "redo")
                print("PASS GTK Wayland draw, native clipboard PNG, Undo, Redo and restart")
            finally:
                compositor.terminate()
                compositor.wait(timeout=8)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path)
    parser.add_argument("--frames", type=Path)
    options = parser.parse_args()
    verify(options.exe.resolve(), options.frames)
