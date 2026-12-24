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
    build = page.locator("#source-command")
    desktop = page.locator("#desktop")
    expect(client).to_have_value("")
    expect(page.locator("#ask-copy")).to_be_hidden()
    expect(page.locator("#copy")).to_be_hidden()
    client.select_option("opencode")
    expect(prompt).to_contain_text("OpenCode")
    page.locator("details.manual summary").click()
    expect(build).to_have_text('python3 -IB scripts/install.py --project "/path/to/project"')
    # Use a stand-in clipboard, including refusal. Never write to the OS.
    page.evaluate("""() => Object.defineProperty(navigator, 'clipboard', {configurable: true,
        value: {writeText: async text => {window.copied = text}}})""")
    for button, content in [("#ask-copy", prompt), ("#copy", command), ("#checkout-copy", build)]:
        page.locator(button).click()
        assert page.evaluate("window.copied") == content.text_content()
    page.evaluate("() => { navigator.clipboard.writeText = async () => { throw Error('denied') } }")
    page.locator("#copy").click()
    expect(page.locator("#copy-note")).to_contain_text("Text selected")
    assert page.evaluate("getSelection().toString()") == command.text_content()
    page.evaluate("delete navigator.clipboard")
    for platform, exe in [("portable", "./inkmosphere"), ("mac", "./Inkmosphere.app/Contents/MacOS/inkmosphere"),
                          ("windows", r".\inkmosphere.exe")]:
        desktop.select_option(platform)
        path = r"C:\path\to\project" if platform == "windows" else "/path/to/project"
        expect(command).to_have_text(f'{exe} install --project "{path}"')
        expect(build).to_be_hidden()
        expect(build).to_be_empty()
    for name, launchers in [("codex", ["@paper", "$paper"]), ("claude-code", ["/paper"]),
                            ("claude-desktop", ["Open an Inkmosphere paper"])]:
        client.select_option(name)
        expect(desktop).to_have_value("linux")
        expect(desktop).to_be_disabled()
        expect(command).to_have_text("./inkmosphere install --" + name)
        expect(build).to_have_text("python3 -IB scripts/install.py --" + name)
        expect(prompt).not_to_contain_text("OpenCode")
        expect(prompt).to_contain_text("--" + name)
        expect(prompt).to_contain_text("open_paper")
        for launcher in launchers:
            expect(prompt).to_contain_text(launcher)
    client.select_option("local")
    expect(desktop).to_be_enabled()
    expect(prompt).not_to_contain_text("open_paper")
    expect(command).to_have_text("./inkmosphere install")
    expect(build).to_have_text("python3 -IB scripts/install.py")
    # Playwright 1.42 treats an empty string as no selection.
    client.select_option(label="Choose your setup")
    expect(client).to_have_value("")
    expect(prompt).to_be_hidden()
    expect(command).to_be_hidden()
    expect(command).to_be_empty()
    expect(build).to_be_empty()
    print("PASS explicit setup choice, client switches, launch instructions and manual commands")


def garden(page):
    toggle = page.locator("#theme")
    page.emulate_media(color_scheme="dark")
    expect(toggle).to_have_attribute("aria-pressed", "true")
    toggle.click()
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    # Clicking or keyboarding to the last step must reveal the actual example.
    page.locator("#step-1").focus()
    page.keyboard.press("ArrowDown")
    expect(page.locator("#chat")).to_be_visible()
    page.keyboard.press("End")
    expect(page.locator("#proof")).to_be_visible()
    expect(page.locator("#step-3")).to_be_focused()
    query = page.locator("#query")
    result = page.locator("#query-status")
    page.locator("#repeat").click()
    expect(result).to_have_text("1 result for “rosemary”")
    expect(result).to_have_text("3 results for “rose”", timeout=7500)
    expect(query).to_have_value("rosemary")
    # A pending example must not overwrite the next run, even across versions.
    query.fill("rose")
    page.locator("#after").click()
    page.locator("#repeat").click()
    expect(result).to_have_text("1 result for “rosemary”")
    expect(page.locator("#outcome")).to_have_text("Late result ignored", timeout=7500)
    expect(result).to_have_text("1 result for “rosemary”")
    expect(page.locator("#plants li")).to_have_count(1)
    query.fill("rose")
    page.locator("#clear-query").click()
    expect(page.locator("#outcome")).to_have_text("Late result ignored", timeout=7500)
    expect(result).to_have_text("Search cleared")
    expect(query).to_have_value("")
    expect(page.locator("#plants li")).to_have_count(0)
    # A lone slow lookup is still a valid result.
    query.fill("rose")
    expect(result).to_have_text("3 results for “rose”", timeout=7500)
    expect(page.locator("#outcome")).to_have_text("Search complete")
    for width in [320, 390, 768, 900, 961, 1024, 1280]:
        page.set_viewport_size({"width": width, "height": 890})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        # Keep the two hero actions together across the tablet breakpoint.
        if width >= 900:
            actions = page.locator(".actions > a")
            first, second = actions.nth(0).bounding_box(), actions.nth(1).bounding_box()
            assert second["y"] < first["y"] + first["height"], width
    page.locator("#terms").click()
    expect(page.locator("#licenses")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#terms")).to_be_focused()
    print("PASS keyboard navigation, themes, search before and after, clear, responsive widths and licenses")


def film(page, expected):
    video = page.locator("#film video")
    expect(video).to_be_hidden()
    page.locator("#watch").click()
    expect(video).to_be_visible()
    expect(video).to_have_js_property("paused", False)
    expect(page.locator("#film track")).to_have_js_property("readyState", 2)
    expect(video).to_have_js_property("videoWidth", 1920)
    expect(video).to_have_js_property("videoHeight", 1080)
    expect(video).to_have_js_property("duration", 100)
    assert video.evaluate("""v => {
      const track = v.textTracks[0]
      return track.kind === "captions" && track.language === "en" && track.mode === "showing" &&
        track.cues.length > 0 && [...track.cues].every(cue => cue.endTime <= v.duration)
    }""")
    cc = page.locator("#captions")
    expect(cc).to_have_attribute("aria-pressed", "true")
    cc.click()
    assert video.evaluate("v => v.textTracks[0].mode") == "disabled"
    cc.click()
    expect(cc).to_have_attribute("aria-pressed", "true")
    video.evaluate("v => v.currentTime = 52.5")
    expect(video).to_have_js_property("seeking", False)
    assert video.evaluate("v => v.textTracks[0].activeCues[0].text") == "Control K keeps the circle."
    page.locator(".movie-notes summary").click()
    expect(page.locator(".movie-notes details")).to_contain_text("The fix gives each search a number.")
    with page.expect_download() as pending:
        page.locator("#download-film").click()
    assert pending.value.path().read_bytes() == expected.read_bytes()
    with page.expect_download() as captions:
        page.locator("#download-captions").click()
    assert captions.value.path().read_bytes() == (Path(__file__).parent / "film/rosemary.vtt").read_bytes()
    page.keyboard.press("Escape")
    expect(video).to_be_hidden()
    expect(video).to_have_js_property("paused", True)
    expect(page.locator("#watch")).to_be_focused()
    print("PASS film playback, English captions, seeking, transcript, exact download and close")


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
    # Replay identical paper coordinates across responsive layouts. A fixed
    # number of CSS pixels covers different ink when the canvas resizes.
    def point(x, y):
        return (box["x"] + box["width"] * x / 1024,
                box["y"] + box["height"] * y / 600)
    x, y = point(338, 270)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x+150, y+70, steps=5)
    page.keyboard.press("Escape")
    page.mouse.up()
    assert pixels() == blank
    page.mouse.move(x, y)
    page.mouse.down()
    for tip in [(608, 270), (572, 303), (608, 270), (572, 237)]:
        page.mouse.move(*point(*tip), steps=3)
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
    parser.add_argument("--film", type=Path, help="check playback and download of the garden search film")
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
        garden(page)
        if args.film:
            film(page, args.film)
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
