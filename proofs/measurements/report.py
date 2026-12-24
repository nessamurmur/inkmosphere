"""Recompute paired timing medians and optionally draw a self-contained report."""
import argparse
from html import escape
import json
import math
from pathlib import Path
from statistics import median

APPS = ("original", "blood")
COLUMNS = {
    "first_ink_ms": ("First visible ink", "Process start to the first frame containing both ink and paper."),
    "motion_ms": ("Ink follows the pointer", "The median of 17 moves. Each move waited for ink four pixels behind the pointer."),
    "clipboard_ms": ("Copy through first paste", "Ctrl+Shift+C through reading the entire PNG with xclip."),
    "repeat_ms": ("Paste the same picture again", "The second request had to return exactly the same bytes."),
    "undo_ms": ("Undo", "Key press to a complete Undo record. Median of three edits per run."),
    "redo_ms": ("Redo", "Key press to a complete Redo record. Median of three edits per run."),
    "opened_pss_mib": ("Memory after opening", "Proportional memory of the app and its children, sampled half a second after ink appeared."),
    "edited_pss_mib": ("Memory after editing", "A second sample after copying the picture and performing three Undo and Redo pairs."),
}


def validate(data):
    if len(data) < 4 or len(data) % 2:
        raise ValueError("Expected pairs of launches followed by two median records")
    pairs = (len(data) - 2) // 2
    observations = {name: [] for name in APPS}
    for index, row in enumerate(data[:-2]):
        pair, slot = divmod(index, 2)
        name = APPS[(pair + slot) % 2]
        if (row.get("pair"), row.get("app")) != (pair + 1, name):
            raise ValueError(f"Expected {name} in pair {pair + 1} at line {index + 1}")
        for k in COLUMNS:
            value = row[k]
            if value is None and k.endswith("_pss_mib"):
                continue
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"Invalid {k} in {name} pair {pair + 1}")
        observations[name].append(row)
    totals = {}
    for name, row in zip(APPS, data[-2:], strict=True):
        expected = {"median": name, "pairs": pairs}
        for k in COLUMNS:
            values = [r[k] for r in observations[name]]
            if None not in values:
                expected[k] = round(median(values), 2)
        if expected != row:
            raise ValueError(f"The {name} summary disagrees with the measurements. Expected {expected}")
        totals[name] = expected
    return observations, totals


def chart(key, observations, totals, names):
    title, note = COLUMNS[key]
    unit = "ms" if key.endswith("_ms") else "MiB"
    if any(key not in totals[app] for app in APPS):
        return f'<article><h3>{title}</h3><p>Memory readings were incomplete.</p></article>'
    largest = max(totals[app][key] for app in APPS)
    bars = []
    for app in APPS:
        value = totals[app][key]
        width = 100 * value / largest
        bars.append(f'<div class="row"><span>{names[app]}</span><span class="track">'
                    f'<i class="{app}" style="width:{width:.4f}%"></i></span>'
                    f'<b>{value:.2f} {unit}</b></div>')
    pairs = []
    for i, (a, b) in enumerate(zip(*observations.values(), strict=True), start=1):
        pairs.append(f'<tr><th>{i}</th><td>{a[key]:.2f}</td><td>{b[key]:.2f}</td></tr>')
    return (f'<article><h3>{title}</h3>{"".join(bars)}<p>{note}</p>'
            f'<details><summary>See all observations</summary><table>'
            f'<thead><tr><th>Pair</th><th>{names["original"]} ({unit})</th>'
            f'<th>{names["blood"]} ({unit})</th></tr></thead>'
            f'<tbody>{"".join(pairs)}</tbody></table></details></article>')


def report(observations, totals, original, blood):
    names = dict(original="Original", blood="Blood")
    n = totals["blood"]["pairs"]
    charts = "".join(chart(k, observations, totals, names) for k in COLUMNS)
    return HEADER + f"""
    <p>Tests opened the same 2,049 strokes and 81,920 points in both applications.
    The original was <strong>{escape(original)}</strong> and the Blood version was
    <strong>{escape(blood)}</strong>. Launch order alternated across {n} pairs.</p>
    <p>Each bar shows a median. Shorter bars mean less time or memory.
    Compare the bars within each measure. Open the tables for individual runs.</p>
    </header><main><section>{charts}</section></main>
    <footer><strong>How to read the results</strong>
    <p>Each measurement used the same machine, a fresh X11 display and a new copy of the journal.
    Polling every 3 ms limits precision. A complete record can be visible before it has synced to disk.
    Memory figures are samples. The timing excludes the physical display and stylus.</p>
    <p>Measured with <code>tests/blood/timing.py</code>. Small differences in these readings
    are inconclusive.</p></footer></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("measurements", type=Path)
    parser.add_argument("--html", type=Path, help="new file for the chart and all observations")
    parser.add_argument("--original", default="the reference build")
    parser.add_argument("--blood", default="the comparison build")
    opts = parser.parse_args()
    try:
        data = [json.loads(s) for s in opts.measurements.read_text(encoding="utf-8").splitlines()]
        observations, totals = validate(data)
        if opts.html:
            page = report(observations, totals, opts.original, opts.blood)
            with opts.html.open("x", encoding="utf-8") as out:
                out.write(page)
    except (OSError, AttributeError, KeyError, OverflowError, ValueError) as exc:
        parser.error(str(exc))
    print(f"PASS {len(observations['blood'])} pairs, alternating order and all recorded medians")


HEADER = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Inkmosphere · Drawing and clipboard timings</title>
<style>
*{box-sizing:border-box}body{--ink:#192c3c;--accent:#096961;--rule:#bbceca;max-width:1280px;margin:0 auto;
padding:clamp(18px,4vw,62px);color:var(--ink);background:#fdfcf8;font:16px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums}
h1,h2,h3,p {margin:0}header {border-top:3px solid var(--accent);padding:24px 0 10px}
h1 {font:normal clamp(34px,5vw,60px)/1.14 Georgia,serif;letter-spacing:-.025em;margin:14px 0}
h2 {font-size:24px;margin:30px 0 12px}h3{font-weight:590;margin:0 0 18px;font-size:19px}
strong,summary {color:var(--accent);font-weight:600}
section{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:clamp(20px,4vw,60px)}
article{border-top:1px solid var(--rule);padding:20px 0;break-inside:avoid}
p{max-width:79ch;margin:8px 0}article p,footer p{font-size:15px;color:#435569}
article p{margin:16px 0 10px;min-height:3em}
.row{display:grid;grid-template-columns:64px 1fr 96px;gap:10px;align-items:center;margin:7px 0;font-size:15px}
.track {height:14px;background:#e3eae7;border-radius:3px}
b{text-align:right;font-weight:590}i{display:block;height:100%;border-radius:3px}
.original{background:#66778a}.blood{background:#0d756c}summary{cursor:pointer;font-size:14px;padding:4px 0}
table{width:100%;border-collapse:collapse}td,th{font-size:14px;text-align:right;padding:5px;border-bottom:1px solid #dbe3df}
tr th:first-child{text-align:left}footer{margin:18px 0;padding:24px 0;border-top:1px solid var(--rule)}
@media(max-width:750px){section{grid-template-columns:1fr}article p{min-height:0}.row{gap:5px}}
</style>
<header><strong>Inkmosphere &nbsp; / &nbsp; Linux x64</strong>
<h1>Drawing on a long paper</h1>"""


if __name__ == "__main__":
    main()
