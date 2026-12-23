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

COMMAND = ["blood", "test", "--engine", "native"]
CASES = {
    "late": {
        "member": "client",
        "files": ["paper/client/binding.blood", "paper/client/retry_tests.blood",
                  "paper/client/protocol.blood", "paper/client/state.blood",
                  "paper/client/delivery.blood", "paper/ink/delivery.blood"],
        "undo": [("g.attempt == attempt && !success", "!success")],
        "failure": "Earlier failure cannot cancel a successful overlapping retry",
    },
    "undo": {
        "member": "store",
        "files": ["paper/ink/page.blood", "paper/store/retry_tests.blood", "paper/ink/event.blood",
                  "paper/store/journal.blood", "paper/store/path.blood", "paper/store/pages.blood"],
        "undo": [("if p.by_id.lookup_str(e.id)", "if e.base != p.revision() && p.by_id.lookup_str(e.id)")],
        "failure": "A late stroke cannot reappear after undo and reopen",
    },
}


def copy_files(dest, name):
    for filename in CASES[name]["files"]:
        path = dest / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / filename, path)
    # Keep the exercise independent of GUI bindings and external packages.
    (dest / "workspace.blood").write_text('Workspace { members: ["paper/*"], toolchain: "0.0.20" }\n')
    member = CASES[name]["member"]
    (dest / "paper/ink/package.blood").write_text('Package { name: "ink", caps: [] }\n')
    (dest / "paper" / member / "package.blood").write_text(
        'Package { name: "' + member + '", deps: [Dep { name: "ink" }] }\n')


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
    marker = 'test "' + spec["failure"] + '"'
    if tests_text.count(marker) != 1:
        raise ValueError(f"Update the {name} exercise to match the tests")
    tests.write_text(tests_text[:tests_text.index(marker)].rstrip() + "\n")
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


def verify(base, name):
    spec = CASES[name]

    def test(project, failure=False):
        p = subprocess.run(COMMAND, cwd=project, timeout=120, text=True,
                           env=dict(os.environ, BLOOD_NO_VERDICT_CACHE="1"),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if (p.returncode != 0) != failure or (failure and (spec["failure"] not in p.stdout or "failed=1" not in p.stdout or "refused=0" not in p.stdout)):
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
            print("Run the native Linux app with", shlex.join(["./inkmosphere", "--chat", str(area / "drawing/page.paper")]))
            print("Run the browser edition with", shlex.join(["./inkmosphere", "--data", str(area / "drawing")]))
        print("Project", output)
        print("Test directory", output)
        print(shlex.join(COMMAND))
    else:
        parser.error("Use --verify alone or specify a case and directory")
