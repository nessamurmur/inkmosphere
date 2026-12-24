"""Drive the built browser assets through failed opening and rejected writes.

The test holds one save at the network boundary. Chromium grants access
only to its synthetic microphone. The first stroke must remain on disk.
"""
import argparse
from io import BytesIO
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from portable import ORIGIN, launch


def draw(page, y):
    page.mouse.move(60, y)
    page.mouse.down()
    page.mouse.move(230, y, steps=8)
    page.mouse.up()


def check_banner(page, expected, frames, label):
    banner = page.locator("#paper-status")
    expect(banner).to_be_visible(timeout=5000)
    expect(banner).to_contain_text(expected)
    assert banner.get_attribute("role") == "status"
    box = banner.bounding_box()
    for axis, size in (("x", "width"), ("y", "height")):
        assert 0 <= box[axis] < box[axis] + box[size] <= page.viewport_size[size]
    frame = page.screenshot()
    if frames:
        (frames / (label + ".png")).write_bytes(frame)
    pixels = Image.open(BytesIO(frame)).convert("RGB")
    assert pixels.getpixel((140, 290)) == (253, 252, 248), "expected unmarked paper"
    if label == "write":
        for y in (120, 180):
            assert pixels.getpixel((140, y))[0] < 80, "saved and pending ink must stay visible"


def check(browser, binary, case, frames):
    with TemporaryDirectory() as tmp, launch(binary, Path(tmp), {}) as (_, headers):
        page = browser.new_page(viewport={"width": 360, "height": 640})
        page.set_default_timeout(10000)
        page.context.grant_permissions(["microphone"], origin=ORIGIN)
        operations, held, errors = [], [], []
        page.on("pageerror", lambda err: errors.append(str(err)[:160]))

        def request(route):
            op = route.request.post_data_json["op"]
            operations.append(op)
            if op == "open" and case == "invalid":
                response = route.fetch()
                data = response.json()
                data["events"] = [dict(base=3, id="gap", change=dict(kind="draw", points=[[5, 6]]))]
                route.fulfill(response=response, json=data)
            elif op == "save" and operations.count("save") == 2:
                held.append(route)
            else:
                route.continue_()

        page.route(ORIGIN + "/paper", request)
        if case == "missing":
            page.route(ORIGIN + "/paper.js", lambda route: route.abort())
        elif case == "wasm":
            page.route(ORIGIN + "/paper.wasm", lambda route: route.fulfill(status=503, body=b""))
        page.add_init_script("""
            window.tracks = []
            const acquire = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices)
            navigator.mediaDevices.getUserMedia = async opts => {
                const stream = await acquire(opts)
                tracks.push(...stream.getTracks())
                return stream
            }
        """)
        try:
            page.goto(ORIGIN + "/#" + headers["X-Inkmosphere"])
            journal = Path(tmp) / "book/page.paper"
            if case == "write":
                expect(page).to_have_title(re.compile("^Paper ready"))
                with page.expect_response(lambda r: r.url == ORIGIN + "/paper" and
                                          r.request.post_data_json["op"] == "save") as first:
                    draw(page, 120)
                assert first.value.ok
                original = journal.read_bytes()
                assert original.count(b"\n") == 1
                draw(page, 180)
                expect(page.locator("#paper-status")).to_have_count(0)
                page.keyboard.down("v")
                expect(page).to_have_title(re.compile("^Listening"))
                assert page.evaluate("tracks.length === 1 && tracks[0].readyState === 'live'")
                save, = held
                save.fulfill(status=507, json={"error": "Drawing storage full"})
                expect(page).to_have_title(re.compile("^Save failed"))
                assert page.evaluate("tracks[0].readyState === 'ended'"), "microphone still active after save failed"
                page.keyboard.up("v")
                message = "Save failed"
                expected = ["open", "save", "save"]
            else:
                original = journal.read_bytes() if journal.exists() else b""
                message = {"missing": "Opening", "wasm": "update", "invalid": "drawing"}[case]
                expected = ["open"] if case == "invalid" else []
            check_banner(page, message, frames, case)
            draw(page, 290)
            page.keyboard.press("Escape")
            page.keyboard.press("Control+Enter")
            page.keyboard.press("v")
            page.wait_for_timeout(250)
            check_banner(page, message, None, case)
            assert operations == expected, operations
            assert page.evaluate("tracks.length") == int(case == "write")
            assert (journal.read_bytes() if journal.exists() else b"") == original
            assert not errors, errors
        finally:
            page.close()
    print(f"PASS {case} failure visible, no new input, no recording or share, journal unchanged", flush=True)


def run(opts):
    if opts.frames:
        opts.frames.mkdir(parents=True, exist_ok=False)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=opts.chromium, chromium_sandbox=True,
                                     args=["--disable-background-networking", "--use-fake-device-for-media-stream"])
        try:
            for case in ("write", "invalid", "wasm", "missing"):
                check(browser, opts.binary.resolve(strict=True), case, opts.frames)
        finally:
            browser.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("--chromium", default="chromium")
    p.add_argument("--frames", type=Path)
    run(p.parse_args())
