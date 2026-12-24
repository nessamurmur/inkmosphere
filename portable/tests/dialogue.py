"""Two explicit shares from the same tab, with a spoken correction in between."""
import json
from io import BytesIO
import shutil
import time

from PIL import Image, ImageChops

from desktop import gesture, request, speak, stdio, title
from sketches import late, loop, undo


def preview(frames, page):
    """Compare actual browser frames. No other connector is allowed to move."""
    start = time.monotonic()
    clock, tips = [], []
    while time.monotonic()-start < 4.2:
        clock.append(round(time.monotonic()-start, 4))
        png = page.screenshot(path=frames/f"motion-{len(clock):03d}.png")
        with Image.open(BytesIO(png)) as image:
            shot = image.convert("RGB")
        if len(clock) == 1:
            initial = shot
        else:
            box = ImageChops.difference(initial,shot).getbbox()
            if box:
                x, y, right, bottom = box
                assert 327 <= x < right <= 609 and 335 <= y < bottom <= 415, box
        # A solid column of accent ink inside the lasso locates the arrowhead.
        pixels = shot.load()
        columns = [x for x in range(342,594)
                   if sum(pixels[x,y] == (13,117,108) for y in range(354,398)) >= 3]
        tips.append(max(columns, default=342))
        page.wait_for_timeout(15)
    travel, origin = 0, tips[0]
    for previous, x in zip(tips,tips[1:]):
        if x < previous:
            origin = x
        travel = max(travel, x-origin)
    assert len(clock) >= 12 and travel >= 145, tips
    (frames/"timing.json").write_text(json.dumps(dict(seconds=clock, tip_x=tips)))
    print("PASS",len(clock),"browser frames, second arrow moved right",travel,"pixels, no motion outside")


def turns(opts, page, folder, audio):
    """Yield once per handoff so the consumer can finish its reply."""
    first, more, region = {"late": late, "undo": undo}[opts.case]()
    frames = opts.output/"frames"
    frames.mkdir()
    book = folder / "page.paper"
    prior = None
    for turn, strokes, wav in (("ask", first, opts.wav), ("clarify", more, opts.reply)):
        page.evaluate("navigator.clipboard.writeText('before the gesture')")
        for index, path in enumerate(strokes):
            gesture(page, path)
            page.screenshot(path=frames/f"{turn}-{index:02d}.png")
        if prior:
            assert stdio(opts, "read_sheet", prior)["isError"]
            page.keyboard.press("r")
            gesture(page, region)
            title(page, "Region selected")
        page.wait_for_timeout(500)
        saved = book.read_bytes()
        revision = len(first) + (len(more) if prior else 0)
        assert saved.count(b"\n") == revision
        image = page.screenshot(path=opts.output / f"{turn}-canvas.png")
        # Only the virtual microphone changes. The same page stays open.
        shutil.copyfile(wav, audio)
        speak(page, wav if opts.recorder_clock else None)
        assert page.evaluate("navigator.clipboard.readText()") == "before the gesture"
        uid, text = request(page)
        assert uid != prior and text.count("[withheld]") == 1
        ink = stdio(opts, "read_ink", uid)["structuredContent"]
        if prior:
            assert ink["scope"] == "region"
            assert ink["size"] == [b-a for a, b in zip(*region)]
            ids = {s["id"] for s in ink["strokes"]}
            # The new star is private. Every other new stroke must be present.
            assert revision not in ids
            assert set(range(len(first)+1,revision)) <= ids
            assert any(i <= len(first) for i in ids)
        else:
            assert ink["scope"] == "sheet" and len(ink["strokes"]) == len(first)
        assert ink["revision"] == revision
        (opts.output / f"{turn}-request.txt").write_text(text+"\n")
        (opts.output / f"{turn}-ink.json").write_text(json.dumps(ink)+"\n")
        prior = uid
        yield turn
        assert book.read_bytes() == saved
    page.keyboard.press("Escape")
    title(page, "Withdrawn")
    page.wait_for_timeout(250)
    assert stdio(opts, "read_sheet", uid)["isError"]
    page.reload()
    title(page, "Paper ready")
    page.keyboard.press("Home")
    page.wait_for_timeout(250)
    assert page.screenshot() == image and book.read_bytes() == saved
    print("PASS two gestures, no automatic handoff, private star excluded, both IDs revoked, exact reopen")
    if opts.case == "late":
        # Ask for a visual answer about the same second send after reopening.
        page.keyboard.press("l")
        gesture(page, loop(469,373,142,46))
        title(page, "Write or dictate")
        shutil.copyfile(opts.motion, audio)
        speak(page, opts.motion if opts.recorder_clock else None)
        line, text = request(page)
        assert line != uid and stdio(opts, "read_ink", line)["isError"]
        (opts.output/"motion-request.txt").write_text(text+"\n")
        yield "motion"
        title(page, "Preview only")
        preview(frames, page)
        assert book.read_bytes() == saved
        page.keyboard.press("Control+k")
        title(page, "Motion kept")
        after = book.read_bytes()
        assert after.startswith(saved) and after[len(saved):].count(b"\n") == 1
        event = json.loads(after[len(saved):].split(b"\t",1)[1])
        assert event["change"] == {"kind":"animate_arrow_right", "stroke_id":7}
        assert stdio(opts, "read_sheet", line)["isError"]
        page.reload()
        title(page, "Paper ready")
        page.keyboard.press("Home")
        page.wait_for_timeout(740)
        page.screenshot(path=opts.output/"kept.png")
        page.keyboard.press("Control+z")
        page.wait_for_timeout(350)
        assert page.screenshot() == image
        assert book.read_bytes().count(b"\n") == revision+2
        print("PASS second connector preview changed no bytes, Keep added one event, reopen and Undo restored pixels")
    yield "done"
