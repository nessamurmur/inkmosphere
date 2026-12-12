"""Check fault detection against copies of the *implementation*, independent of Z3.

Run against a trusted extracted example. The original sources stay untouched.
"""
from argparse import ArgumentParser
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def run(path, *args):
    return subprocess.run([sys.executable, "-B", *args], cwd=path, timeout=90,
                          capture_output=True, text=True)


def check(path):
    if not __debug__:
        raise RuntimeError("Use a Python interpreter with assertions enabled")
    for suite in (["-m", "unittest"], ["check_model.py"]):
        result = run(path, *suite)
        if result.returncode:
            raise AssertionError("Unmodified example failed\n" + result.stderr)
    changes = [
        ("extra retry", "RETRIES = 3", "RETRIES = 4", "check_model.py"),
        ("one nanosecond early", "DELAY_NS = 2_000_000_000", "DELAY_NS = 1_999_999_999", "check_model.py"),
        ("runs before eligible", "job.ready_at <= now", "job.ready_at <= now + DELAY_NS", "check_model.py"),
        ("revives completed work", 'job.status == "queued" and job.ready_at <= now',
         'job.status != "failed" and job.ready_at <= now', "check_model.py"),
        ("countdown rounds down", "(remaining + 999_999_999)", "remaining", "check_properties.py"),
    ]
    source = (path / "worker.py").read_text()
    for label, expected, fault, probe in changes:
        if source.count(expected) != 1:
            raise AssertionError("Review implementation and update the fault for " + label)
        with tempfile.TemporaryDirectory(prefix="ink-worker-") as directory:
            work = Path(directory)
            for file in path.glob("*.py"):
                shutil.copyfile(file, work / file.name)
            (work / "worker.py").write_text(source.replace(expected, fault))
            direct = run(work, "-m", "unittest")
            if direct.returncode != 1 or "FAIL:" not in direct.stderr or "ERROR:" in direct.stderr:
                raise AssertionError("Unit tests did not catch " + label + "\n" + direct.stderr)
            result = run(work, probe)
            markers = ("AssertionError: Shortest failing trace",) if probe == "check_model.py" else (
                "Failing test case:", "Falsifying example:")
            if result.returncode != 1 or not any(m in result.stderr for m in markers) or "AssertionError" not in result.stderr:
                raise AssertionError("Missing counterexample for " + label + "\n" + result.stderr)
            summary = result.stderr.split("\n\nYou can reproduce")[0].strip()
            first = next(i for i, line in enumerate(summary.splitlines()) if any(m in line for m in markers))
            example = " ".join(" ".join(line.partition("#")[0] for line in summary.splitlines()[first:]).split())
            print("PASS", label, "detected by unit tests and", probe)
            print(" ", example.strip())
    assert (path / "worker.py").read_text() == source


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("example", type=Path, help="example folder from a trusted distribution")
    check(parser.parse_args().example.resolve())
