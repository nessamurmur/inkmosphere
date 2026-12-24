"""Check the practice gesture and install choices on a local single-file build."""
import argparse
from base64 import b64decode
from hashlib import sha256
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def install_choices(page):
    client = page.locator("#client")
    prompt = page.locator("#ask")
    command = page.locator("#commands")
    expect(client).to_have_value("")
    expect(page.locator("#ask-copy")).to_be_hidden()
    expect(page.locator("#copy")).to_be_hidden()
    client.select_option("opencode")
    expect(prompt).to_contain_text("OpenCode")
    page.locator("details.manual summary").click()
    page.select_option("#desktop", "windows")
    expect(command).to_contain_text("py -3.12 -IB scripts/install.py --project")
    for name, launchers in [("codex", ["@paper", "$paper"]), ("claude-code", ["/paper"]),
                            ("claude-desktop", ["Open an Inkmosphere paper"])]:
        client.select_option(name)
        expect(page.locator("#desktop")).to_have_value("linux")
        expect(command).to_have_text("python3 -IB scripts/install.py --" + name)
        expect(prompt).not_to_contain_text("OpenCode")
        expect(prompt).to_contain_text("--" + name)
        expect(prompt).to_contain_text("open_paper")
        for launcher in launchers:
            expect(prompt).to_contain_text(launcher)
    client.select_option("local")
    expect(prompt).not_to_contain_text("open_paper")
    expect(command).to_have_text("python3 -IB scripts/install.py")
    # Playwright 1.42 treats an empty string as no selection.
    client.select_option(label="Choose your setup")
    expect(client).to_have_value("")
    expect(prompt).to_be_hidden()
    expect(command).to_be_hidden()
    print("PASS explicit setup choice, client switches, launch instructions and manual commands")


def review(page):
    canvas = page.locator("#practice")
    button = page.locator("#suggest")
    def pixels():
        return canvas.evaluate("el => el.toDataURL()")

    def right(points, interrupt=False):
        canvas.scroll_into_view_if_needed()
        box = canvas.bounding_box()
        x, y = box["x"]+box["width"]*.38, box["y"]+box["height"]*.5
        page.mouse.move(x,y)
        page.mouse.down(button="right")
        for dx,dy in points:
            page.mouse.move(x+dx,y+dy,steps=6)
        if interrupt:
            page.evaluate("window.dispatchEvent(new Event('blur'))")
        page.mouse.up(button="right")

    before = pixels()
    button.click()
    expect(button).to_have_text("Keep arrow")
    expect(page.locator("#paper-tip")).to_contain_text("large ✓")
    shown = pixels()
    assert shown != before
    tick = [(50,60),(172,-63)]
    right(tick, interrupt=True)
    right([tick[-1]])
    assert pixels() == shown
    expect(page.locator("#save")).to_be_disabled()
    right([(-109,0)])
    assert pixels() == before
    button.click()
    right(tick)
    kept = pixels()
    assert kept not in (before,shown)
    page.locator("#undo-stroke").click()
    assert pixels() == before
    button.click()
    button.click()
    assert pixels() == kept
    page.locator("#undo-stroke").click()
    assert pixels() == before
    print("PASS practice preview, interruption, straight drag, dismissal, check mark, button parity and Undo")
    return [before, shown, kept]


def draw(page):
    canvas = page.locator("#practice")
    def pixels():
        return canvas.evaluate("el => el.toDataURL()")

    # Use the same frame times in both builds. Leave drawing, event delivery,
    # painting, serialization and downloads to the actual page and browser.
    states = page.evaluate("""() => {
        const raf = window.requestAnimationFrame, cancel = window.cancelAnimationFrame
        const clock = performance.now, play = document.querySelector("#run")
        let next
        try {
          performance.now = () => 30
          window.requestAnimationFrame = f => { next = f; return 1 }
          window.cancelAnimationFrame = () => { next = null }
          play.click()
          const frames = [30, 300, 1350, 1700, 2410, 3426, 4680].map(now => {
            const callback = next
            next = null
            callback(now)
            return document.querySelector("#practice").toDataURL()
          })
          if (next || !play.textContent.includes("Play arrows")) throw Error("playback did not finish")
          return frames
        } finally {
          window.requestAnimationFrame = raf
          window.cancelAnimationFrame = cancel
          performance.now = clock
        }
    }""")
    assert len(set(states)) == len(states)
    original = pixels()
    page.locator("#blank").click()
    blank = pixels()
    assert blank != original
    expect(page.locator("#save")).to_be_disabled()
    box = canvas.bounding_box()
    x, y = box["x"]+box["width"]*.33, box["y"]+box["height"]*.45
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x+150, y+70, steps=5)
    page.keyboard.press("Escape")
    page.mouse.up()
    assert pixels() == blank
    page.mouse.move(x, y)
    page.mouse.down()
    for dx, dy in [(175, 0), (151, 21), (175, 0), (151, -21)]:
        page.mouse.move(x+dx, y+dy, steps=3)
    page.mouse.up()
    marked = pixels()
    assert marked not in (original, blank)
    expect(page.locator("#paper-tip")).to_contain_text("Arrow added")
    with page.expect_download() as transfer:
        page.locator("#save").click()
    download = transfer.value
    assert download.suggested_filename == "Inkmosphere-sketch.png"
    assert download.path().read_bytes() == b64decode(marked.split(",")[1])
    page.locator("#restore").click()
    assert pixels() == original
    for expected in (marked, blank, original):
        page.locator("#undo-stroke").click()
        assert pixels() == expected
    expect(page.locator("#undo-stroke")).to_be_disabled()
    print("PASS timed playback, canceled pen, manual arrow, exact PNG, reset and three Undo steps")
    return [*states, blank, marked]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("single",type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--source", type=Path, help="check the actual source download against this ZIP")
    parser.add_argument("--chromium",default="/usr/bin/chromium")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium,chromium_sandbox=True,
                                     args=["--disable-background-networking"])
        page = browser.new_page(viewport={"width":1280,"height":890},reduced_motion="reduce")
        faults = []
        page.on("pageerror",lambda exc:faults.append(type(exc).__name__))
        # Serve exactly the built file in memory. Block every other request
        # including unexpected imports, remote fonts and analytics.
        origin = "https://practice.test/"
        html = args.single.read_bytes()
        requests = []
        def local(route):
            requests.append(route.request.url)
            if route.request.url == origin:
                route.fulfill(content_type="text/html; charset=utf-8", body=html)
            else:
                route.abort()
        page.route("**/*", local)
        page.goto(origin+"#paper")
        def exercise():
            return [sha256(raw.encode()).digest() for raw in review(page) + draw(page)]
        frames = exercise()
        install_choices(page)
        if args.source:
            with page.expect_download() as pending:
                page.locator("#source").click()
            download = pending.value
            assert download.suggested_filename == "Inkmosphere-source.zip"
            assert download.path().read_bytes() == args.source.read_bytes()
            print("PASS browser download matches the release source archive byte for byte")
        if args.reference:
            html = args.reference.read_bytes()
            page.reload()
            before = exercise()
            assert before == frames, [i for i, (a,b) in enumerate(zip(before, frames)) if a != b]
            print(f"PASS all {len(frames)} practice snapshots identical to the reference")
        assert not faults, faults
        assert requests == [origin] * (2 if args.reference else 1), requests
        browser.close()
