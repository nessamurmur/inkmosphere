"""Read real GTK clipboard PNGs and compare every pixel with the MCP renderer."""
import argparse
import base64
from io import BytesIO
from pathlib import Path
import random
import shutil
import subprocess
import uuid

from PIL import Image
from Xlib import X

from android import example, read_sheet
from desktop import CTRL, SHIFT, HEADER, events, isolated, launch, wait_for
from journal import encode
from session import close
from volume import fixture


def pictures():
    yield "dot", [[[10, 20]]]
    yield "bent", [[[4, 3], [13, 5], [12, 16], [12, 8]]]
    yield "tall", [[[4, -200000], [4, 200000]]]
    yield "wide", [[[-200000, 4], [200000, 4]]]
    yield "diagram", example()
    dice = random.Random(147)
    strokes = [[[dice.randrange(280), dice.randrange(280)] for _ in range(5)] for _ in range(100)]
    # Adding more strokes can cover intermediate shades. Keep candidates
    # on opposite sides of the 256-color boundary.
    yield "overlap", strokes[:80]
    yield "dense", strokes
    yield "long", None


def pixels(blob):
    with Image.open(BytesIO(blob)) as picture:
        assert picture.format == "PNG"
        return picture.size, picture.convert("RGBA").tobytes()


def paste_in_browser(chromium, env, expected):
    # Use a real X11 paste into a separate app on the same private display.
    # Browsers may re-encode the PNG when placing it on the paste event.
    from playwright.sync_api import sync_playwright

    program = shutil.which(chromium)
    if not program:
        raise SystemExit(f"No Chromium executable at {chromium}")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=program, env=env, headless=False,
                                     args=["--ozone-platform=x11"])
        try:
            page = browser.new_page(offline=True)
            page.set_content('<div contenteditable="true">Paste here</div>')
            page.evaluate("""() => {
                document.addEventListener("paste", async event => {
                    event.preventDefault()
                    const files = event.clipboardData.files
                    if (files.length !== 1 || files[0].type !== "image/png" ||
                        event.clipboardData.getData("text/plain")) {
                        window.received = "unexpected clipboard contents"
                        return
                    }
                    const pic = await createImageBitmap(files[0])
                    const canvas = document.createElement("canvas")
                    canvas.width = pic.width
                    canvas.height = pic.height
                    canvas.getContext("2d").drawImage(pic, 0, 0)
                    pic.close()
                    window.received = canvas.toDataURL()
                }, {once: true})
            }""")
            page.locator("div").click()
            page.keyboard.press("Control+v")
            page.wait_for_function("() => Boolean(window.received)", timeout=15000)
            url = page.evaluate("window.received")
            header, _, raw = url.partition(",")
            assert header == "data:image/png;base64", header
            assert pixels(base64.b64decode(raw, validate=True)) == pixels(expected)
        finally:
            browser.close()


def exercise(exe, save=None, chromium=None):
    if save:
        save.mkdir(parents=True, exist_ok=False)
    for name, lines in pictures():
        with isolated(None) as (env, root, ui):
            path = root.parent / "drawing.paper"
            if lines is None:
                original = fixture(path)
                lines = [e["change"]["points"] for e in events(path)]
            else:
                original = HEADER + b"".join(
                    encode({"id": str(uuid.UUID(int=i+1)), "base": i,
                            "change": {"kind": "draw", "points": points}})
                    for i, points in enumerate(lines)
                )
                path.write_bytes(original)
            expected = read_sheet(exe, lines)
            with launch(exe, env, "--chat", path) as app:
                ui.focus()
                atom = ui.display.intern_atom("CLIPBOARD")
                ui.press(CTRL, SHIFT, "c")
                wait_for(lambda: ui.display.get_selection_owner(atom) != X.NONE, "PNG", 20)
                reader = ["xclip", "-selection", "clipboard", "-out", "-target", "image/png"]
                actual = subprocess.check_output(reader, env=env, timeout=20)
                assert actual == subprocess.check_output(reader, env=env, timeout=20)
                if chromium:
                    paste_in_browser(chromium, env, expected)
                close(app, ui)
            assert path.read_bytes() == original
            size, data = pixels(actual)
            assert (size, data) == pixels(expected), name
            if name == "overlap":
                with Image.open(BytesIO(actual)) as png:
                    assert png.getcolors(256) is not None
            if name == "dense":
                with Image.open(BytesIO(expected)) as mcp:
                    assert mcp.getcolors(256) is None
                assert actual == expected
            if name == "long":
                assert len(actual) < len(expected)
            if save:
                (save / f"{name}-clipboard.png").write_bytes(actual)
                (save / f"{name}-mcp.png").write_bytes(expected)
            print(f"PASS {name} {size} pixels. MCP {len(expected)} bytes, clipboard {len(actual)} bytes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--chromium", help="Also paste the images into an offline Chromium tab over X11")
    options = parser.parse_args()
    exercise(options.exe.resolve(), options.save, options.chromium)
    if options.chromium:
        print("PASS all eight clipboard PNGs pasted into Chromium without text or any pixel changes")
