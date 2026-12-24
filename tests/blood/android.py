"""Require identical Blood JNI and Linux MCP output, then compare against 119eba2."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import zlib

from device import focused
from mcp import client, snapshot
from pixels import compare

ROOT = Path(__file__).resolve().parents[2]
OLD = "70152f6114d1cc48c2635c5f9d4395a577dfc83899b3dc4470220b1b07eaa8b4"


def driver_focus():
    paper = "mCurrentFocus=Window{e u0 dev.inkmosphere/dev.inkmosphere.PaperActivity}"
    editor = "mCurrentFocus=Window{f u0 dev.inkmosphere.project/dev.inkmosphere.ProjectActivity}"
    receipt = "mCurrentFocus=Window{a u0 test.local.receipt/test.local.receipt.Receipt}"
    assert focused("native", paper.replace("dev.inkmosphere.PaperActivity", ".PaperActivity"))
    for kind, expected, other in (("native", paper, editor), ("web", editor, paper)):
        assert focused(kind, expected)
        for lost in (other, receipt, "mCurrentFocus=null", expected.replace("u0", "u7"),
                     expected.replace("Activity}", "ActivityExtra}"), editor.replace("Project", "Linked")):
            assert not focused(kind, lost)
    print("PASS Android driver requires the expected foreground Activity before drawing and scoring")


def example():
    lines = []
    for row in (ROOT/"examples/workflow.txt").read_text().splitlines():
        v = list(map(int, row.split()))
        points = []
        for i in range(0, len(v), 2):
            point = v[i:i+2]
            if points[-1:] != [point]:
                points.append(point)
        lines.append(points)
    return lines


def read_sheet(exe, paths):
    xs, ys = zip(*(p for path in paths for p in path))
    left, top = min(xs)-18, min(ys)-18
    content = {"scope": "sheet", "revision": len(paths),
               "size": [max(xs)+18-left, max(ys)+18-top],
               "strokes": [{"id": i, "points": [[x-left,y-top] for x,y in path]}
                           for i,path in enumerate(paths,1)]}
    with tempfile.TemporaryDirectory() as folder:
        home = Path(folder)
        with client(exe.resolve(), home) as c, snapshot(home, {"Drawing": content}) as (key, _):
            c.init()
            result = c.tool("read_sheet", share_id=key["share_id"])
            assert not result["isError"], result
            return base64.b64decode(result["content"][1]["data"], validate=True)


def check(exe, evidence, reference):
    lines = example()
    assert len(lines) == 47
    png = read_sheet(exe, lines)
    if evidence:
        events = (evidence/"android.paper").read_bytes()
        header = b"Digital Paper 1\t"
        assert events.startswith(header) and events.endswith(b"\n")
        for i, (path, row) in enumerate(zip(lines, events[len(header):].splitlines(), strict=True)):
            crc, body = row.split(b"\t")
            assert int(crc) == zlib.crc32(body)
            event = json.loads(body)
            assert event["base"] == i
            assert event["change"] == {"kind": "draw", "points": [[x-1356, y] for x,y in path]}
        assert png == (evidence/"android-share.png").read_bytes()
        print("PASS all 47 Android paths, journal frame checksums and byte-identical Linux MCP picture")
    original = (ROOT/"android/verification/reference.png").read_bytes()
    assert hashlib.sha256(original).hexdigest() == OLD
    if reference:
        assert original == read_sheet(reference, lines)
    score = compare(base64.b64encode(original), base64.b64encode(png))
    print(f"PASS Linux MCP SHA-256 {hashlib.sha256(png).hexdigest()}, original ink overlap {score:.4%}")
    assert score >= 0.998


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path)
    parser.add_argument("evidence", type=Path, nargs="?")
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    driver_focus()
    check(args.exe, args.evidence, args.reference)
