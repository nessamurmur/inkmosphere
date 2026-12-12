"""Create two disposable projects and drawings from Inkmosphere source.

The learner starts with passing tests. Review restores the withheld tests in
a fresh directory. Only --verify runs code, and only on the reference copies.
"""
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "portable/tests"))
import sketches

CASES = {
    "late": {
        "files": ["scripts/opencode/index.js", "tests/opencode.test.mjs", "tests/opencode-fixture.mjs",
                  "scripts/opencode/connected.mjs"],
        "undo": [("          // An older failed prompt must not close a later submission's tools.\n", ""),
                 ("if (entry.submission === attempt) entry.submission = null", "entry.submission = null")],
        "hide": ('test("overlapping sends', 'test("a missing or disconnected'),
        "failure": "earlier failure revoked the retry",
        "test": ["node", "--test", "tests/opencode.test.mjs"],
    },
    "undo": {
        "files": ["portable/host/" + n for n in (
            "journal.go", "journal_test.go", "mcp.go", "mcp_test.go", "main.go", "conversation.go", "go.mod", "version.json")],
        "undo": [('\tif j.seen[item.ID] {\n\t\treturn errors.New("edit id already used")\n\t}\n', "")],
        "hide": ("func TestLateStrokeAfterUndoAndReopen", "func TestRestartRetryAndTornTail"),
        "failure": "late stroke was appended again after Undo",
        "test": ["go", "test", "-count=1", "-v", "."],
    },
}


def copy_files(dest, name):
    for filename in CASES[name]["files"]:
        path = dest / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / filename, path)
    if name == "undo":
        assets = dest / "portable/host/assets"
        assets.mkdir()
        shutil.copyfile(ROOT / "portable/web/index.html", assets / "index.html")


def start(base, name):
    spec = CASES[name]
    base.mkdir(mode=0o700)
    project = base / "project"
    copy_files(project, name)
    source, tests = (project / f for f in spec["files"][:2])
    code = source.read_text()
    for before, after in spec["undo"]:
        if code.count(before) != 1:
            raise ValueError(f"Update the {name} exercise to match the source")
        code = code.replace(before, after)
    source.write_text(code)
    tests_text = tests.read_text()
    first, last = (tests_text.index(s) for s in spec["hide"])
    tests.write_text((tests_text[:first] + tests_text[last:]).replace('\t"fmt"\n\t"hash/crc32"\n', ''))
    paper = base / "drawing"
    paper.mkdir()
    paths, _, _ = getattr(sketches, name)()
    with (paper / "page.paper").open("xb") as stream:
        stream.write(b"Digital Paper 1\t")
        for i, points in enumerate(paths):
            row = json.dumps(dict(base=i, id="starter-" + str(i),
                                  change=dict(kind="draw", points=points)), separators=(",", ":")).encode()
            stream.write(str(zlib.crc32(row)).encode() + b"\t" + row + b"\n")
    return project


def review(base, name):
    target = CASES[name]["files"][0]
    proposed = base.resolve(strict=True) / "project" / target
    if proposed.resolve(strict=True) != proposed or not proposed.is_file():
        raise ValueError("Expected a regular file inside the exercise")
    result = Path(tempfile.mkdtemp(prefix="review-", dir=base))
    copy_files(result, name)
    shutil.copyfile(proposed, result / target)
    return result


def where(project, name):
    return project / "portable/host" if name == "undo" else project


def verify(base, name):
    spec = CASES[name]

    def test(project, failure=False):
        p = subprocess.run(spec["test"], cwd=where(project, name), timeout=120, text=True,
                           env=dict(os.environ, GOWORK="off", GOPROXY="off", GOTOOLCHAIN="local"),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if (p.returncode != 0) != failure or (failure and spec["failure"] not in p.stdout):
            raise RuntimeError(p.stdout[-3000:])
        if failure:
            print("Caught", spec["failure"])
        else:
            print("PASS", name, project.name)

    project = start(base, name)
    test(project)
    test(review(base, name), failure=True)
    target = spec["files"][0]
    shutil.copyfile(ROOT / target, project / target)
    test(review(base, name))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES, nargs="?")
    parser.add_argument("directory", type=Path, nargs="?")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify and not args.case and not args.directory:
        with tempfile.TemporaryDirectory() as tmp:
            for case in CASES:
                verify(Path(tmp) / case, case)
    elif args.case and args.directory and not args.verify:
        area = args.directory.absolute()
        output = (review if args.review else start)(area, args.case)
        if args.review:
            print("Review the proposed code before running it. Only the source file was copied.")
        else:
            print("Launch the desktop app with --data", shlex.quote(str(area / "drawing")))
        print("Project", output)
        print("Test directory", where(output, args.case))
        print(shlex.join(CASES[args.case]["test"]))
    else:
        parser.error("Use --verify alone or specify a case and directory")
