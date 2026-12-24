"""Make a portable visual record from a passing compare.sh --all run."""

import base64
from html import escape
import json
from pathlib import Path
import subprocess
import sys


HEADER = """<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
<title>Inkmosphere · Drawing comparison</title>
<style>
* {box-sizing:border-box}
body {font:16px/1.5 system-ui,sans-serif;color:#192c3c;background:#fdfcf8;
      margin:auto;max-width:1490px;padding:clamp(18px,4vw,60px)}
h1,h2,h3,p,figure {margin:0}
h1 {font:normal clamp(34px,5vw,62px)/1.14 Georgia,serif;letter-spacing:-.025em;margin:14px 0}
h2 {font-size:26px;font-weight:600}
h3 {font-size:18px}
p {max-width:76ch;margin:.3em 0 1em}
header {border-top:3px solid #0d756c;padding:26px 0 0}
a,strong,figcaption {color:#096961}
nav {display:flex;gap:10px 22px;flex-wrap:wrap;margin:18px 0}
a {text-underline-offset:4px}
label {cursor:pointer}
input {accent-color:#0d756c;width:1.1rem;height:1.1rem;vertical-align:middle;margin:0 7px 3px 0}
section {margin-top:30px;padding-top:20px;border-top:1px solid #bcd0cd}
article {margin:24px 0 40px;break-inside:avoid}
.pair {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
figcaption {font-size:14px;font-weight:600;margin-bottom:5px}
.panel {border:1px solid #d8ddd9;display:grid;place-items:center;min-height:82px;
        height:calc(100% - 26px);background:white;overflow:hidden;border-radius:8px}
img {display:block;max-width:100%;max-height:77vh;object-fit:contain}
.hairline img {width:100%;height:6px;object-fit:fill;image-rendering:pixelated}
#stack:checked ~ main .pair {grid-template-columns:1fr}
@media(max-width:740px){.pair {grid-template-columns:1fr}input,label {display:none}}
@media print {nav,input,label {display:none}article {page-break-inside:avoid}}
</style>
<body id="top">
<header><strong>Inkmosphere &nbsp; / &nbsp; Verification</strong>
<h1>Drawing the same paper twice</h1>
"""


def pair(title, note, images, labels, kind=""):
    figures = []
    for label, data in zip(labels, images, strict=True):
        if not base64.b64decode(data, validate=True).startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Expected a PNG frame")
        caption = escape(label)
        figures.append(f'<figure><figcaption>{caption}</figcaption><div class="panel">'
                       f'<img alt="{escape(title)} · {caption}" src="data:image/png;base64,{data}">'
                       '</div></figure>')
    return (f'<article><h3>{escape(title)}</h3><p>{escape(note)}</p>'
            f'<div class="pair {kind}">{"".join(figures)}</div></article>')


def build(work, base, output):
    revision = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    if subprocess.call(["git", "diff", "--quiet", "HEAD", "--"]):
        revision += " with local changes"
    labels = ("Original · " + base[:7], "Blood · " + revision)
    scores = json.loads((work / "ink.json").read_text())
    report = [HEADER, f"""
    <p>Across <strong>{scores['count']} visible pairs</strong> the average overlap was
    <strong>{scores['mean']:.4%}</strong> and the lowest was <strong>{scores['worst']:.4%}</strong>.
    Blood also recovered {scores['restored']} exports where the original showed a blank image.</p>
    <nav><a href="#exports">Exported ink</a><a href="#browser">Browser</a>
    <a href="#linux">Linux desktop</a></nav></header>
    <input type="checkbox" id="stack"><label for="stack">Stack the images for a larger view</label>
    <main><section id="exports"><h2>Exported ink</h2>
    <p>The score counts colored ink, excluding the white background. Each set must average at
    least 99.5% with no visible pair below 98%. The two examples below have the lowest overlap
    in their respective sets. Compare the original PNG files at the same scale.</p>"""]
    examples = scores["examples"]
    for key, title in (("original", "Original test set"), ("curves", "Sampled curves")):
        case = examples[key]
        operation = case["operation"]
        if key == "curves":
            _, seed, span, steps = operation.split(".")
            operation = f"{int(span):,} drawing units and {int(steps):,} sampling intervals, seed {seed}"
        note = f"Pair #{case['index']} · {operation} · {case['score']:.4%} overlap"
        report.append(pair(title, note, case["images"], labels))
    report.append(pair("Recovered hairline", "One of the formerly blank 1,600 × 1 images. "
                       "Both strips are shown six pixels tall. The test checks continuity separately.",
                       examples["restored"]["images"], labels, "hairline"))

    def frames(path, title, note):
        data = [base64.b64encode((work / (side + "-" + path + ".png")).read_bytes()).decode("ascii")
                for side in ("old-release", "release")]
        report.append(pair(title, note, data, labels))

    report.append('</section><section id="browser"><h2>Browser</h2>'
                  '<p>These are paired captures from separate Chromium sessions. The test compares ink, '
                  'journal events and outcomes. Animation timing and window text can vary between runs.</p>')
    frames("web/example/sample", "Open the example", "Both builds start with 44 paths.")
    frames("web/example/region", "Read just the selected area", "The client receives a PNG of the crop.")
    frames("web/drawing/preview", "Preview an arrow", "The original journal remains unchanged until Keep.")
    frames("web/drawing/kept", "Lose the first reply and restart", "The retried edit appears exactly once.")
    frames("web/drawing/restored", "Undo after restart", "Redo followed by Undo restores the same pixels.")
    report.append('</section><section id="linux"><h2>Linux desktop</h2>'
                  '<p>The desktop drivers send mouse and keyboard events to each native window under X11. '
                  'The voice test uses recorded test input and local speech recognition.</p>')
    frames("frames/desktop/region", "Select a region", "The short line on the right stays private.")
    frames("frames/desktop/preview", "Inspect a proposed stroke", "The teal preview is still outside the journal.")
    frames("frames/desktop/reopened", "Reopen a drawing", "The next Undo still reaches the previous edit.")
    frames("frames/voice/private", "Dictate privately", "A separate action is required to send the note.")
    frames("frames/desktop/help", "Inspect shortcuts", "Shift+H opens the keyboard and pen controls.")
    frames("frames/session/save-as", "Save a copy", "The new sheet inherits the history. Undo leaves the original intact.")
    report.append('</section></main><a href="#top">Back to the results</a></body></html>')
    output.write_text("\n".join(report), encoding="utf-8")
    print(f"Visual comparison saved in {output}")


if __name__ == "__main__":
    build(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
