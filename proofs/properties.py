"""Repeat the Blood properties with more trials and a fresh, reproducible set of seeds.

Only the numeric arguments of verify.property change in a temporary copy.
The full native suite, including the original exhaustive checks, runs there.
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
OPTIONS = re.compile(r"(verify\.property\(\s*seed:\s*)([\d_]+)(\s*,\s*trials:\s*)([\d_]+)(\s*\))")


def prepare(work, offset, scale):
    for name in ("workspace.blood", "package.lock"):
        shutil.copyfile(ROOT / name, work / name)
    for name in ("paper", "tests/blood/oracle", "tests/blood/setupfixture"):
        shutil.copytree(ROOT / name, work / name)
    trials = {}

    def options(match):
        prefix, seed, middle, count, end = match.groups()
        seed = int(seed) + offset
        count = int(count) * scale
        if seed in trials or not (0 < seed < 2**64 and 0 < count < 2**64):
            raise ValueError(f"Duplicate seed or out-of-range input at {match.group()}")
        trials[seed] = count
        return f"{prefix}{seed}{middle}{count}{end}"

    for path in sorted((work / "paper").rglob("*.blood")):
        original = path.read_text(encoding="utf-8")
        updated, n = OPTIONS.subn(options, original)
        if n != original.count("verify.property("):
            raise ValueError(f"Review property options in {path.relative_to(work)}")
        if n:
            path.write_text(updated, encoding="utf-8")
    if not trials:
        raise ValueError("Missing Blood properties")
    return len(trials), sum(trials.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offset", type=int, default=1_000_000, help="add this to every property seed")
    parser.add_argument("--scale", type=int, default=12, help="multiply each property's trial count")
    args = parser.parse_args()
    if args.offset < 0 or args.scale < 1:
        parser.error("Use a nonnegative offset and a positive scale")
    with tempfile.TemporaryDirectory(prefix="ink-properties-") as folder:
        work = Path(folder)
        count, total = prepare(work, args.offset, args.scale)
        label = f"{count} Blood properties, {total:,} trials, offset {args.offset}, scale {args.scale}"
        print(f"Running {label}", flush=True)
        subprocess.run(["blood", "pkg", "fetch"], cwd=work, check=True)
        subprocess.run(["blood", "test", "--release", "--engine", "native", "--timeout", "900"],
                       cwd=work, env=dict(os.environ, BLOOD_NO_VERDICT_CACHE="1"), check=True)
        print(f"PASS {label}")


if __name__ == "__main__":
    main()
