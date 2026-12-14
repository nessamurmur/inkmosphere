"""Check the practice gesture and install choices on a local single-file build."""
import argparse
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
    client.select_option("")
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("single",type=Path)
    parser.add_argument("--chromium",default="/usr/bin/chromium")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium,chromium_sandbox=True,
                                     args=["--disable-background-networking"])
        page = browser.new_page(viewport={"width":1280,"height":890},reduced_motion="reduce")
        faults = []
        page.on("pageerror",lambda exc:faults.append(type(exc).__name__))
        page.route("http**://**/*",lambda route:route.abort())
        page.goto(args.single.resolve().as_uri()+"#paper")
        review(page)
        install_choices(page)
        assert not faults, faults
        browser.close()
