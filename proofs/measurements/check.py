"""Recompute the stored Linux timing and repeat-paste results without a display."""
import json
import math
from pathlib import Path
import re
from statistics import median

from report import APPS, validate


def check_pastes(rows):
    timed_first = "first_ms" in rows[0]
    count = len(rows[0]["ms"])
    if len(rows) < 4 or len(rows) % 2 or not count:
        raise ValueError("Expected paired launches, nonempty readings and two summary lines")
    first = {app: [] for app in APPS}
    samples = {app: [] for app in APPS}
    for i, row in enumerate(rows[:-2]):
        pair, slot = divmod(i, 2)
        app = APPS[(pair + slot) % 2]
        if (row["pair"], row["app"]) != (pair + 1, app):
            raise ValueError(f"Expected {app} at line {i+1}")
        if len(row["ms"]) != count or ("first_ms" in row) != timed_first:
            raise ValueError(f"Changed the number of paste requests at line {i+1}")
        samples[app].extend(row["ms"])
        if timed_first:
            first[app].append(row["first_ms"])
    for app, summary in zip(APPS, rows[-2:], strict=True):
        for value in first[app] + samples[app]:
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"Invalid time for {app}")
        ordered = sorted(samples[app])
        n = len(ordered)
        expected = dict(app=app, count=n, median_ms=round(median(ordered), 3),
                        p95_ms=ordered[math.ceil(.95 * n)-1], max_ms=max(ordered),
                        over100=sum(value > 100 for value in ordered))
        if timed_first:
            expected["median_first_ms"] = round(median(first[app]), 3)
        if expected != summary:
            raise ValueError(f"Incorrect {app} statistics. Expected {expected}")
    return sum(map(len, samples.values()))


def check_frames(rows):
    if len(rows) < 4 or len(rows) % 2:
        raise ValueError("Expected paired frame measurements and two summaries")
    hashes = {}
    launches = {app: [] for app in APPS}
    for i, row in enumerate(rows[:-2]):
        pair, slot = divmod(i, 2)
        app = APPS[(pair + slot) % 2]
        if (row["pair"], row["app"]) != (pair + 1, app):
            raise ValueError(f"Expected {app} at line {i+1}")
        digest = row["sha256"]
        if not re.fullmatch("[0-9a-f]{64}", digest) or hashes.setdefault(app, digest) != digest:
            raise ValueError(f"Unexpected executable for {app} at line {i+1}")
        trials = row["samples"]
        if [r["action"] for r in trials] != ["undo", "redo"] * 6:
            raise ValueError(f"Expected six Undo/Redo pairs at line {i+1}")
        medians = {}
        for action in ("undo", "redo"):
            for key in ("line_ms", "frame_ms"):
                values = [r[key] for r in trials if r["action"] == action]
                if any(type(t) not in (int, float) or not math.isfinite(t) or t <= 0 for t in values):
                    raise ValueError(f"Invalid {action} time at line {i+1}")
                medians[f"{action}_{key}"] = round(median(values), 4)
        if row["medians"] != medians:
            raise ValueError(f"Incorrect medians at line {i+1}")
        launches[app].append(medians)
    if len(set(hashes.values())) != 2:
        raise ValueError("Expected two different applications")
    for app, summary in zip(APPS, rows[-2:], strict=True):
        values = launches[app]
        overall = {k: round(median(r[k] for r in values), 3) for k in values[0]}
        if summary != dict(median=app, pairs=len(values), **overall):
            raise ValueError(f"Incorrect frame summary for {app}")
    return 12 * (len(rows) - 2)


def main():
    desktop = repeats = frames = 0
    for path in sorted(Path(__file__).parent.glob("*.jsonl")):
        try:
            data = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            if path.stem.endswith("-frames"):
                frames += check_frames(data)
            elif path.stem.endswith(("-pastes", "-clipboard")):
                repeats += check_pastes(data)
            else:
                validate(data)
                desktop += len(data) - 2
        except (KeyError, IndexError, ValueError, TypeError) as error:
            raise SystemExit(f"Check {path.name}. {error}") from error
    print(f"PASS recomputed summaries for {desktop} desktop launches and {repeats:,} repeat pastes")
    print(f"PASS recomputed {frames} Undo and Redo frame measurements")


if __name__ == "__main__":
    main()
