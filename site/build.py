"""Build a local site folder and an optional self-contained HTML preview."""
import argparse
from base64 import b64encode
from functools import cache
import hashlib
from html import escape
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "portable"))
from sample import example_events  # noqa: E402


def read(path):
    return path.read_text(encoding="utf-8")


def worker_log():
    """Use the bundled worker's deterministic virtual clock. No external client."""
    output = subprocess.check_output(
        [sys.executable, "-B", ROOT / "examples/worker/demo.py"], text=True,
    )
    rows = []
    names = {"request-1": "Invoice", "request-2": "Receipt"}
    for line in output.splitlines():
        when, key, _, attempt, status, _ = line.split(maxsplit=5)
        label = names[key]
        if status == "done":
            text = f"<b>{label} sent</b>"
        elif status == "queued":
            text = f"{label} waits after attempt {int(attempt)}"
        else:
            raise ValueError("Check the example before describing this outcome")
        time = float(when.removesuffix("s"))
        rows.append(f'<li><time datetime="PT{time:g}S">{time:g}s</time>{text}</li>')
    return "".join(rows)


def source_files(path):
    """Catch common packaging mistakes. A human must still review the archive."""
    with zipfile.ZipFile(path) as archive:
        paths = [PurePosixPath(name) for name in archive.namelist()]
        allowed = {".github", ".gitignore", ".gitattributes", ".editorconfig"}
        for name in paths:
            if (name.is_absolute() or "\\" in str(name) or ":" in str(name)
                    or any(p.startswith(".") and p not in allowed for p in name.parts)
                    or set(name.parts) & {"target", "node_modules"}
                    or name.name.endswith(".paper.lock")
                    or name.suffix.lower() in {".key", ".pem", ".p12", ".jks", ".paper", ".keystore"}):
                raise ValueError("Check for private or generated files in the source archive")
        if not any(p.name == "LICENSE" and len(p.parts) <= 2 for p in paths):
            raise ValueError("Include the project license in the source archive")
        if archive.testzip():
            raise ValueError("Source archive failed verification")
    return path.read_bytes()


def transcript(captions):
    lines = read(captions).splitlines()
    if not lines or not lines[0].startswith("WEBVTT") or not any("-->" in s for s in lines):
        raise ValueError("Use a WebVTT file with timed English captions")
    return escape(" ".join(s.strip() for s in lines[1:] if s.strip() and "-->" not in s and not s.isdigit()))


@cache
def practice():
    """Build once, with no WASI or host imports."""
    subprocess.run(["blood", "pkg", "fetch"], cwd=ROOT, check=True)
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "practice.wasm"
        subprocess.run(["blood", "build", "practice.root", "--emit", "cdylib",
                        "--target", "wasm32-unknown-unknown", "-o", output], cwd=ROOT, check=True)
        return b64encode(output.read_bytes()).decode("ascii")


def content(film, captions, source, project=None):
    template = read(HERE / "index.html")
    target = "my existing Inkmosphere checkout"
    links = ""
    if project:
        match = re.fullmatch(r"([\w-]+/[\w.-]+)(?:@([a-zA-Z0-9][\w./-]{0,119}))?", project, re.ASCII)
        if not match or ".." in project or "//" in project or project.endswith(("/", ".")):
            raise ValueError("Use a GitHub owner/repository or owner/repository@ref")
        slug, ref = match.groups()
        url = f"https://github.com/{slug}"
        guide = ref or "main"
        links = f'<a rel="noreferrer" href="{url}/blob/{guide}/INSTALL.md">Setup guide</a>'
        if ref is None:
            latest = f"{url}/releases/latest"
            target = f"the latest stable release at {latest}"
            links += f'<a rel="noreferrer" href="{latest}">Latest release</a>'
        else:
            target = f"{url} at {ref}"
            number = r"(?:0|[1-9][0-9]*)"
            if re.fullmatch(fr"v{number}\.{number}\.{number}", ref):
                links += f'<a rel="noreferrer" href="{url}/releases/tag/{ref}">Release on GitHub</a>'
    template = template.replace("@@PROJECT@@", escape(target))
    files = {p.name: p.read_bytes() for p in (HERE / "assets").iterdir()
             if p.suffix in (".woff2", ".svg", ".webp", ".png") or p.name.endswith("-LICENSE.txt")}
    for tag, keep in {"film": film, "no-film": not film, "source": source, "no-source": not source}.items():
        pattern = rf"<!-- {tag} -->(.*?)<!-- /{tag} -->"
        template = re.sub(pattern, r"\1" if keep else "", template, flags=re.S)
    if film:
        files.update({"film.mp4": film.read_bytes(), "film.vtt": captions.read_bytes(),
                      "cover.webp": (ROOT / "docs/cover.webp").read_bytes()})
        template = template.replace("@@TRANSCRIPT@@", transcript(captions))
    if source:
        files["source.zip"] = source_files(source)

    # Both variants run the same in-memory Blood desk, including when offline.
    paths = [[(x, y - 72) for x, y in e["change"]["points"]] for e in example_events()]
    abi = re.sub(r"^export ", "", read(ROOT / "scripts/opencode/abi.mjs"), flags=re.M)
    js = "\n".join(['(() => {', '"use strict"', abi,
                    'const bytes = Uint8Array.from(atob("' + practice() + '"), c => c.charCodeAt(0))',
                    'const practice = session(new WebAssembly.Instance(new WebAssembly.Module(bytes)).exports, "practice")',
                    "const sample = " + json.dumps(paths, separators=(",", ":")),
                    read(HERE / "page.js"), "})()"])
    digest = b64encode(hashlib.sha256(js.encode()).digest()).decode()
    template = (template.replace("@@HASH@@", digest)
                .replace("@@CSS@@", read(HERE / "paper.css"))
                .replace("@@WORKER@@", worker_log())
                .replace("@@LICENSE@@", escape(read(ROOT / "LICENSE")))
                .replace("@@BLOOD@@", escape(read(ROOT / "notices/Blood.txt")))
                .replace("@@JS@@", js))
    needed = set(re.findall(r"@@([\w.-]+)@@", template))
    return template, {key: files[key] for key in sorted(needed) if key != "LINKS"}, links


def address(name, data):
    mime = {".woff2": "font/woff2", ".svg": "image/svg+xml", ".webp": "image/webp",
            ".txt": "text/plain;charset=utf-8", ".png": "image/png", ".mp4": "video/mp4",
            ".zip": "application/zip", ".vtt": "text/vtt"}[Path(name).suffix]
    return f"data:{mime};base64," + b64encode(data).decode()


def check_output(out, single, files):
    """A rebuild cannot leave a previous private source ZIP or film in the site."""
    if out == HERE or HERE.is_relative_to(out) or out == HERE / "assets":
        raise ValueError("Choose a dedicated output folder")
    targets = {out / "index.html", out / "assets", *(out / "assets" / name for name in files)}
    if out.exists() and any(p not in targets or p.is_symlink() for p in out.rglob("*")):
        raise ValueError("The output folder has other files. Use --out with a fresh directory.")
    if single and (single.suffix.lower() != ".html" or single.exists()
                   or single.is_symlink() or single.resolve().is_relative_to(out)):
        raise ValueError("Choose a new --single HTML file outside the output folder")


def build(args):
    pages = getattr(args, "pages", False)
    project = getattr(args, "project", None)
    if pages and (args.source or not project):
        raise ValueError("A Pages build needs a project reference and excludes source downloads")
    template, files, links = content(args.film, args.captions, args.source, project)
    out = args.out.resolve()
    check_output(out, args.single, files)
    (out / "assets").mkdir(parents=True, exist_ok=True)
    page = template.replace("@@LINKS@@", links if pages else "")
    single = template.replace("@@LINKS@@", "")
    for name, data in files.items():
        link = "assets/" + name
        (out / link).write_bytes(data)
        page = page.replace(f"@@{name}@@", link)
        if args.single:
            single = single.replace(f"@@{name}@@", address(name, data))
    (out / "index.html").write_bytes(page.encode())
    if pages:
        (out / ".nojekyll").touch(exist_ok=False)
    if args.single:
        args.single.write_bytes(single.encode())
        print(args.single)
    print(out / "index.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "dist")
    parser.add_argument("--film", type=Path, help="approved 56-second H.264 MP4")
    parser.add_argument("--captions", type=Path, help="English WebVTT for this take")
    parser.add_argument("--source", type=Path, help="a separately reviewed source ZIP")
    parser.add_argument("--single", type=Path, help="also write a complete, offline HTML file")
    parser.add_argument("--pages", action="store_true", help="create a static GitHub Pages tree without private attachments")
    parser.add_argument("--project", help="owner/repository for the latest release, or owner/repository@ref")
    args = parser.parse_args()
    if bool(args.film) != bool(args.captions):
        parser.error("Use --film and --captions together")
    build(args)
