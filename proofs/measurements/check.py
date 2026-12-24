"""Recompute the stored Linux timing and repeat-paste results without a display."""
import json
import math
from pathlib import Path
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


def main():
    desktop = repeats = 0
    for path in sorted(Path(__file__).parent.glob("*.jsonl")):
        try:
            data = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            if path.stem.endswith(("-pastes", "-clipboard")):
                repeats += check_pastes(data)
            else:
                validate(data)
                desktop += len(data) - 2
        except (KeyError, IndexError, ValueError, TypeError) as error:
            raise SystemExit(f"Check {path.name}. {error}") from error
    print(f"PASS recomputed summaries for {desktop} desktop launches and {repeats:,} repeat pastes")


if __name__ == "__main__":
    main()
