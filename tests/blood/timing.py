"""Time the same long paper on two extracted Linux releases in alternating order.

These measurements describe this host. They are not pass thresholds. Each run
starts a fresh app, X11 server and journal. Keep other CPU use low.
"""
import argparse
from io import BytesIO
import json
from pathlib import Path
from statistics import median
import subprocess
import time

from PIL import Image
from Xlib import X, XK
from Xlib.ext import xtest

from desktop import CTRL, SHIFT, events, isolated, launch
from session import close
from volume import COUNT, fixture


def wait(check):
    deadline = time.perf_counter() + 25
    while time.perf_counter() < deadline:
        if check():
            return
        time.sleep(.003)
    raise TimeoutError(check)


def memory(pid):
    """Point-in-time proportional resident set for the app and its descendants."""
    todo, seen, kib = [pid], set(), 0
    try:
        while todo:
            child = todo.pop()
            if child in seen:
                continue
            seen.add(child)
            root = Path("/proc") / str(child)
            children = subprocess.run(["ps", "--ppid", str(child), "-o", "pid="],
                                      capture_output=True, text=True)
            if children.returncode > 1 or children.stderr:
                return None
            todo.extend(map(int, children.stdout.split()))
            lines = (root / "smaps_rollup").read_text().splitlines()
            kib += next(int(line.split()[1]) for line in lines if line.startswith("Pss:"))
    except (OSError, StopIteration):
        return None
    return round(kib / 1024, 1)


def visible(ui):
    window = ui.find("Inkmosphere")
    if window is None:
        return False
    ui.window = window
    # The fixture fills the upper left with little chevrons. Require ink
    # and paper to avoid timing the window allocation or a black surface.
    hist = ui.frame(None).crop((40, 40, 420, 320)).convert("L").histogram()
    return sum(hist[:110]) > 400 and sum(hist[240:]) > 50000


def send(ui, *keys):
    # The ordinary interactive test driver pauses between key presses.
    # Here send the same sequence directly so those pauses are not timed.
    codes = [ui.display.keysym_to_keycode(XK.string_to_keysym(k)) for k in keys]
    assert all(codes)
    for kind, sequence in ((X.KeyPress, codes), (X.KeyRelease, reversed(codes))):
        for code in sequence:
            xtest.fake_input(ui.display, kind, code)
    ui.display.sync()


def elapsed(start):
    return round((time.perf_counter() - start) * 1000, 1)


def measure(executable):
    with isolated(None) as (env, root, ui):
        path = root.parent / "long.paper"
        prefix = fixture(path)
        start = time.perf_counter()
        with launch(executable, env, "--chat", path) as app:
            wait(lambda: visible(ui))
            first = elapsed(start)
            ui.window.set_input_focus(X.RevertToParent, X.CurrentTime)
            ui.display.sync()
            time.sleep(.5)
            opened = memory(app.proc.pid)
            atom = ui.display.intern_atom("CLIPBOARD")
            assert ui.display.get_selection_owner(atom) == X.NONE
            start = time.perf_counter()
            send(ui, CTRL, SHIFT, "c")
            wait(lambda: ui.display.get_selection_owner(atom) != X.NONE)
            data = subprocess.check_output(
                ["xclip", "-selection", "clipboard", "-out", "-target", "image/png"], env=env, timeout=20)
            copy = elapsed(start)
            picture = Image.open(BytesIO(data))
            assert picture.format == "PNG" and 1599 <= picture.width <= 1601
            picture.verify()
            times = []
            with path.open("rb", buffering=0) as journal:
                for keys in [(CTRL, "z"), (CTRL, SHIFT, "z")] * 3:
                    time.sleep(.35)
                    journal.seek(0, 2)
                    start = time.perf_counter()
                    send(ui, *keys)
                    wait(lambda: journal.read().endswith(b"\n"))
                    times.append(elapsed(start))
            used = memory(app.proc.pid)
            close(app, ui)
        assert path.read_bytes().startswith(prefix)
        log = events(path)
        assert len(log) == COUNT + 7
        assert [e["change"] for e in log[-6:]] == [
            {"kind": "undo_ink", "edit": COUNT + 1}, {"kind": "redo", "edit": COUNT + 1}] * 3
        return dict(first_ink_ms=first, clipboard_ms=copy, undo_ms=median(times[::2]),
                    redo_ms=median(times[1::2]), opened_pss_mib=opened, edited_pss_mib=used)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("blood", type=Path)
    parser.add_argument("--pairs", type=int, default=6)
    args = parser.parse_args()
    if args.pairs < 1:
        parser.error("At least one pair is required")
    programs = [("original", args.original.resolve()), ("blood", args.blood.resolve())]
    rows = {name: [] for name, _ in programs}
    for i in range(args.pairs):
        for name, program in programs:
            row = measure(program)
            rows[name].append(row)
            print(json.dumps(dict(pair=i + 1, app=name, **row)), flush=True)
        programs.reverse()
    for name, trials in rows.items():
        metrics = {k: median(row[k] for row in trials) for k in trials[0]
                   if all(row[k] is not None for row in trials)}
        print(json.dumps(dict(median=name, pairs=args.pairs, **metrics)))


if __name__ == "__main__":
    main()
