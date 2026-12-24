"""Alternate repeated requests for the same long desktop PNG on private X servers."""
import argparse
import json
from io import BytesIO
from pathlib import Path
from statistics import median
import subprocess
from time import perf_counter, sleep

from PIL import Image
from Xlib import X

from desktop import CTRL, SHIFT, isolated, launch
from session import close
from timing import send, visible, wait
from volume import fixture


def poll(exe, count):
    with isolated(None) as (env, root, ui):
        journal = root.parent / "long.paper"
        original = fixture(journal)
        with launch(exe, env, "--chat", journal) as app:
            wait(lambda: visible(ui))
            ui.window.set_input_focus(X.RevertToParent, X.CurrentTime)
            ui.display.sync()
            sleep(.5)
            atom = ui.display.intern_atom("CLIPBOARD")
            assert ui.display.get_selection_owner(atom) == X.NONE
            cmd = ["xclip", "-selection", "clipboard", "-out", "-target", "image/png"]
            start = perf_counter()
            send(ui, CTRL, SHIFT, "c")
            wait(lambda: ui.display.get_selection_owner(atom) != X.NONE)
            data = subprocess.check_output(cmd, env=env, timeout=20)
            first = round((perf_counter() - start) * 1000, 2)
            image = Image.open(BytesIO(data))
            assert image.format == "PNG" and 1599 <= image.width <= 1601
            image.verify()
            observations = []
            # Each fresh xclip process asks the existing owner for the same bytes.
            for _ in range(count):
                start = perf_counter()
                again = subprocess.check_output(cmd, env=env, timeout=20)
                observations.append(round((perf_counter() - start) * 1000, 2))
                assert data == again
            close(app, ui)
        assert journal.read_bytes() == original
    return first, observations


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("blood", type=Path)
    parser.add_argument("--pairs", type=int, default=4)
    parser.add_argument("--count", type=int, default=100)
    args = parser.parse_args()
    if args.pairs < 1 or args.count < 1:
        parser.error("Choose a positive number of pairs and requests")
    versions = [("original", args.original.resolve()), ("blood", args.blood.resolve())]
    samples = {name: [] for name, _ in versions}
    firsts = {name: [] for name, _ in versions}
    for n in range(args.pairs):
        for name, exe in versions:
            first, obs = poll(exe, args.count)
            firsts[name].append(first)
            samples[name].extend(obs)
            print(json.dumps(dict(pair=n + 1, app=name, first_ms=first, ms=obs)), flush=True)
        versions.reverse()
    for name, values in samples.items():
        values.sort()
        # Use the nearest-rank percentile.
        p95 = values[(len(values) * 95 + 99) // 100 - 1]
        print(json.dumps(dict(app=name, count=len(values), median_first_ms=round(median(firsts[name]), 3),
                              median_ms=round(median(values), 3), p95_ms=p95, max_ms=values[-1],
                              over100=sum(x > 100 for x in values))))


if __name__ == "__main__":
    main()
