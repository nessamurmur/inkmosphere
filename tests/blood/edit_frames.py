"""Measure Undo and Redo to visible ink on a 2,049-stroke paper in Xvfb.

Run in the 0.6.0 source root with both unzipped Linux applications.
This exercises both through the public UI. Timing is descriptive.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import time

from Xlib import X
from Xlib.ext import xtest

from desktop import CTRL, SHIFT, isolated, launch
from session import close
from sheet import records
from timing import COLUMN_GAP, send, visible, wait
from volume import COUNT, fixture


def sample(exe):
    with isolated(None) as (env, root, ui):
        path = root.parent / "long.paper"
        prefix = fixture(path)
        with launch(exe, env, "--chat", path) as app:
            wait(lambda: visible(ui))
            ui.window.set_input_focus(X.RevertToParent, X.CurrentTime)
            ui.display.sync()
            time.sleep(.6)
            origin = ui.root.translate_coords(ui.window, 0, 0)

            def move(y):
                xtest.fake_input(ui.display, X.MotionNotify, x=origin.x + COLUMN_GAP, y=origin.y + y)
                ui.display.sync()

            def ink():
                pixels = ui.window.get_image(COLUMN_GAP, 320, 10, 24, X.ZPixmap, 0xffffffff)
                red = pixels.data[2::4]
                drawn, untouched = red[::10], red[9::10]
                if sum(c > 236 for c in untouched) < 20:
                    return None
                if sum(c < 110 for c in drawn) >= 20:
                    return True
                if sum(c > 236 for c in drawn) >= 20:
                    return False
                return None

            assert ink() is False
            move(240)
            xtest.fake_input(ui.display, X.ButtonPress, 1)
            ui.display.sync()
            try:
                for y in range(250, 421, 10):
                    move(y)
                    time.sleep(.015)
            finally:
                xtest.fake_input(ui.display, X.ButtonRelease, 1)
                ui.display.sync()
            wait(lambda: ink() is True)
            wait(lambda: path.stat().st_size > len(prefix))
            samples = []
            with path.open("rb", buffering=0) as f:
                for redo in [False, True] * 6:
                    time.sleep(.35)
                    assert ink() is (not redo)
                    keys = (CTRL, SHIFT, "z") if redo else (CTRL, "z")
                    f.seek(0, 2)
                    row = bytearray()
                    start = time.perf_counter_ns()
                    send(ui, *keys)
                    first_line, first_frame = None, None
                    while first_line is None or first_frame is None:
                        if first_line is None:
                            row.extend(f.read())
                            if row.endswith(b"\n"):
                                first_line = time.perf_counter_ns()
                        if first_frame is None and ink() is redo:
                            first_frame = time.perf_counter_ns()
                        if time.perf_counter_ns() - start > 15_000_000_000:
                            raise TimeoutError("Missing journal line or frame")
                        if first_line is None or first_frame is None:
                            time.sleep(.001)
                    samples.append(dict(action="redo" if redo else "undo",
                                        line_ms=round((first_line - start)/1e6, 3),
                                        frame_ms=round((first_frame - start)/1e6, 3)))
            time.sleep(.25)
            assert ink() is True
            close(app, ui)
        log = records(path.read_bytes())
        assert path.read_bytes().startswith(prefix)
        assert len(log) == COUNT + 14
        assert log[-13]["change"]["kind"] == "draw"
        assert log[-13]["change"]["points"][-1] == [COLUMN_GAP, 420]
        assert [e["change"] for e in log[-12:]] == [
            {"kind": "undo_ink", "edit": COUNT + 2}, {"kind": "redo", "edit": COUNT + 2}] * 6
        return samples


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("original", type=Path)
    p.add_argument("blood", type=Path)
    p.add_argument("--pairs", type=int, default=12)
    args = p.parse_args()
    if args.pairs < 1:
        p.error('Choose at least one pair.')
    programs = [("original", args.original.resolve()), ("blood", args.blood.resolve())]
    launches = {name: [] for name, _ in programs}
    for i in range(args.pairs):
        for name, program in programs:
            digest = sha256(program.read_bytes()).hexdigest()
            rows = sample(program)
            by_action = {a+"_"+k: round(median(r[k] for r in rows if r["action"] == a), 4)
                         for a in ("undo", "redo") for k in ("frame_ms", "line_ms")}
            launches[name].append(by_action)
            print(json.dumps(dict(pair=i+1, app=name, sha256=digest,
                                  medians=by_action, samples=rows)), flush=True)
        programs.reverse()
    for name, medians in launches.items():
        overall = {k: round(median(row[k] for row in medians), 3) for k in medians[0]}
        print(json.dumps(dict(median=name, pairs=args.pairs, **overall)))


if __name__ == "__main__":
    main()
