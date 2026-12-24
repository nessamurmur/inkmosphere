"""Recreate the architecture on a blank sheet with individual pointer events.

Record actual paper frames at stroke ends and during playback. Compare the
released tool output with the result of opening the bundled example. The
tool receiver is MCPorter, with no model or external service.
"""
import argparse
import json
from pathlib import Path
import subprocess
import time
import zipfile

from desktop import opened, gesture, speak, request, title, stdio, sync_playwright


def check(opts, page, out, _):
    with zipfile.ZipFile(opts.apk) as archive:
        paths = [e["change"]["points"] for e in json.loads(archive.read("assets/sample.json"))]
    frames = out/"frames"
    frames.mkdir()
    page.evaluate("navigator.clipboard.writeText('unchanged')")
    page.screenshot(path=frames/"draw-000.png")
    for i, points in enumerate(paths):
        gesture(page, points)
        page.screenshot(path=frames/f"draw-{i+1:03d}.png")
    page.wait_for_timeout(1300)
    book = (out/"page.paper").read_bytes()
    assert book.count(b"\n") == len(paths) == 44
    assert page.evaluate("navigator.clipboard.readText()") == "unchanged"
    print("PASS simulated 44 ink paths on initially blank Linux sheet, paused, no dispatch")

    page.keyboard.press("Space")
    title(page, "Playing")
    start = time.monotonic()
    timing = []
    while (elapsed := time.monotonic()-start) < 5.45:
        page.screenshot(path=frames/f"play-{len(timing):03d}.png")
        timing.append(round(elapsed,4))
        page.wait_for_timeout(12)
    page.keyboard.press("Space")
    title(page,"Playback stopped")
    (out/"timing.json").write_text(json.dumps(timing))
    print(f"PASS captured {len(timing)} genuine playback frames over {timing[-1]:.2f}s")
    speak(page, opts.wav if opts.recorder_clock else None)
    assert (out/"page.paper").read_bytes() == book
    assert page.evaluate("navigator.clipboard.readText()") == "unchanged"
    uid, prompt = request(page)
    (out/"request.txt").write_text(prompt)
    info = stdio(opts,"read_ink",uid)["structuredContent"]
    assert info == json.loads((opts.example/"ink.json").read_bytes())
    result = subprocess.run([opts.mcporter,"--config","./mcporter.json","call",
                             "inkmosphere.read_sheet","--no-oauth","--args",json.dumps({"share_id":uid}),
                             "--output","json","--save-images",str(out/"agent")],
                            cwd=opts.binary.parent,timeout=30,capture_output=True)
    assert result.returncode == 0
    assert json.loads(result.stdout) == json.loads((opts.example/"metadata.json").read_bytes())
    picture, = (out/"agent").glob("*.png")
    assert picture.read_bytes() == (opts.example/"drawing.png").read_bytes()
    print("PASS hand-replayed paper matches sample image, metadata, dictation and all 491 points")
    page.keyboard.press("Escape")
    title(page,"Withdrawn")
    page.reload()
    title(page,"Paper ready")
    page.screenshot(path=out/"reopened.png")
    assert (out/"reopened.png").read_bytes() == (opts.example/"sample.png").read_bytes()
    print("PASS fresh user paper reopened pixel-identical to example after camera fit")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("apk", type=Path)
    parser.add_argument("example", type=Path, help="Output example directory from desktop.py")
    parser.add_argument("output", type=Path)
    parser.add_argument("--chromium")
    parser.add_argument("--recorder-clock", action="store_true",
                        help="Schedule the desktop WAV on the recorder's Web Audio clock")
    parser.add_argument("--wav", type=Path, required=True)
    parser.add_argument("--mcporter", required=True)
    args = parser.parse_args()
    args.binary = args.binary.resolve()
    args.program = [str(args.binary)]
    args.headful = False
    args.output = args.output.resolve()
    args.output.mkdir(exist_ok=False)
    with sync_playwright() as browser:
        with opened(args,browser,False,args.wav) as case:
            check(args,*case)
