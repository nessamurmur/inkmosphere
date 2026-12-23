"""Open a long journal with a maximum-size stroke and edit it through X11."""
import argparse
from io import BytesIO
from pathlib import Path
import subprocess
import uuid

from PIL import Image, ImageChops, ImageOps
from Xlib import X

from desktop import CTRL, SHIFT, HEADER, events, isolated, launch, wait_for
from journal import encode
from session import close

COUNT = 2048


def fixture(path):
    def record(i, points):
        return encode({"id": str(uuid.UUID(int=i+1)), "base": i, "change": {"kind": "draw", "points": points}})

    with path.open("xb") as stream:
        stream.write(HEADER)
        for i in range(COUNT):
            x, y = (i % 32) * 64, (i // 32) * 28
            dots = [[x+j, y+abs(16-j)] for j in range(32)]
            stream.write(record(i, dots))
        # One continuous stroke. The decoder has to retain the rest of a
        # frame across several 64 KiB reads, even after the last restart.
        points = [[2047-x if y % 2 else x, 1800+6*y] for y in range(8) for x in range(2048)]
        wide = record(COUNT, points)
        assert len(wide) > 2 * 65536
        stream.write(wide)
    return path.read_bytes()


def exercise(exe, env, path, ui):
    with launch(exe, env, "--chat", path) as app:
        ui.focus()
        # Use xclip so the test also handles an INCR clipboard transfer.
        ui.press(CTRL, SHIFT, "c")
        atom = ui.display.intern_atom("CLIPBOARD")
        wait_for(lambda: ui.display.get_selection_owner(atom) != X.NONE, "full PNG", 20)
        data = subprocess.check_output(["xclip", "-selection", "clipboard", "-out", "-target", "image/png"],
                                       timeout=15, env=env)
        picture = Image.open(BytesIO(data))
        assert picture.format == "PNG" and 1599 <= picture.width <= 1601
        assert picture.convert("RGBA").getchannel("A").getextrema() == (255, 255)
        ink = ImageOps.invert(picture.convert("L"))
        # The bottom band belongs only to the large record.
        assert ink.crop((0, ink.height-50, ink.width, ink.height)).getbbox()
        for keys in ((CTRL, "z"), (CTRL, SHIFT, "z")):
            before = path.stat().st_size
            ui.press(*keys)
            wait_for(lambda: path.stat().st_size > before, f"{keys} to append ({exe})", 8)
        close(app, ui)
        return ink


def verify(exe, reference):
    with isolated(None) as (env, root, ui):
        path = root.parent / "long.paper"
        prefix = fixture(path)
        first = exercise(reference or exe, env, path, ui)
        assert path.read_bytes().startswith(prefix)
        prefix = path.read_bytes()
        second = exercise(exe, env, path, ui)
        assert path.read_bytes().startswith(prefix)
        history = events(path)
        assert len(history) == COUNT + 5, len(history)
        assert [e["change"] for e in history[-4:]] == [
            {"kind": "undo_ink", "edit": COUNT+1}, {"kind": "redo", "edit": COUNT+1}
        ] * 2
        assert first.size == second.size
        if reference:
            def mass(image):
                return sum(i*n for i, n in enumerate(image.histogram()))
            ratio = mass(ImageChops.darker(first, second)) / mass(ImageChops.lighter(first, second))
            print(f"Long paper overlap {ratio:.4%}")
            assert ratio >= .98
        else:
            assert first.tobytes() == second.tobytes()
        print("PASS 2,049 strokes, 81,920 samples, multi-buffer record, PNG export and two Undo/Redo pairs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("--reference", type=Path)
    opts = parser.parse_args()
    verify(opts.exe.resolve(), opts.reference.resolve() if opts.reference else None)
