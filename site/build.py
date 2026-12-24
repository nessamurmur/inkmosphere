"""Build a local site folder and an optional self-contained HTML preview."""
import argparse
from base64 import b64encode
from functools import cache
import hashlib
from html import escape
import json
import math
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
# Bind the recording credits to the published take. A different approved
# attachment can still use the player without inheriting those claims.
GARDEN_FILM = "5c0a6cd6f9ac19ab0abddf90c025800c8d634c25204af8888b1d2868e8bf3b4f"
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
            text = f"<b>{label} processed</b>"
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
    # Scene descriptions live beside their cues. The player skips WebVTT
    # NOTE blocks and the transcript presents them between spoken paragraphs.
    blocks = re.split(r"\n[ \t]*\n", read(captions).removeprefix("\ufeff").strip())
    paragraphs, words = [], []
    timed = False

    def flush():
        if words:
            paragraphs.append("<p>" + escape(" ".join(words)) + "</p>")
            words.clear()

    for block in blocks[1:]:
        block = block.strip()
        if block == "NOTE" or block.startswith(("NOTE ", "NOTE\t", "NOTE\n")):
            description = block[4:].strip()
            if description:
                flush()
                paragraphs.append("<p><em>" + escape(description) + "</em></p>")
        else:
            lines = block.splitlines()
            for i, line in enumerate(lines):
                if "-->" in line and i + 1 < len(lines):
                    timed = True
                    words.extend(s.strip() for s in lines[i+1:])
                    break
    flush()
    if not blocks[0].startswith("WEBVTT") or not timed:
        raise ValueError("Use a WebVTT file with timed English captions")
    return "\n".join(paragraphs)


@cache
def practice():
    """Build once, with no WASI or host imports."""
    subprocess.run(["blood", "pkg", "fetch"], cwd=ROOT, check=True)
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "practice.wasm"
        subprocess.run(["blood", "build", "practice.root", "--emit", "cdylib",
                        "--target", "wasm32-unknown-unknown", "-o", output], cwd=ROOT, check=True)
        return b64encode(output.read_bytes()).decode("ascii")


def duration(film, codec="h264"):
    """Keep full media timestamps until the encodes have been compared."""
    probe = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_name",
        "-of", "json", str(film.resolve()),
    ], check=True, stdout=subprocess.PIPE)
    result = json.loads(probe.stdout)
    if codec not in {s.get("codec_name") for s in result["streams"]}:
        raise ValueError(f"Expected {codec} video for {film.name}")
    seconds = float(result["format"]["duration"])
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError(f"Invalid duration for {film.name}")
    return seconds


def project_link(url, label):
    return (f'<a rel="noreferrer" href="{url}">{label} '
            '<svg class="icon" aria-hidden="true"><use href="#slant"/></svg></a>')


def content(film, captions, source, project=None, poster=None, webm=None):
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
        links = project_link(f"{url}/blob/{guide}/INSTALL.md", "Setup guide")
        if ref is None:
            latest = f"{url}/releases/latest"
            target = f"the latest stable release at {latest}"
            links += project_link(latest, "Latest release")
        else:
            target = f"{url} at {ref}"
            number = r"(?:0|[1-9][0-9]*)"
            if re.fullmatch(fr"v{number}\.{number}\.{number}", ref):
                links += project_link(f"{url}/releases/tag/{ref}", "Release on GitHub")
    template = template.replace("@@PROJECT@@", escape(target))
    if project:
        template = template.replace("@@REPO@@", url)

        def doc_link(match):
            path = match[1]
            # A release pin selects installation and connection guides. The
            # example and evidence on this site can postdate that release.
            branch = "main" if path.startswith(("examples/", "paper/models/", "proofs/")) else guide
            return f'<a href="{url}/blob/{branch}/{path}">'

        template = re.sub(r'<a data-doc="([^"]+)">', doc_link, template)
    template = template.replace("@@GARDEN@@", read(HERE / "search.html"))
    version = json.loads(read(ROOT / "portable/host/version.json"))["version"]
    template = template.replace("@@VERSION@@", escape(version))
    files = {p.name: p.read_bytes() for p in (HERE / "assets").iterdir()
             if p.suffix in (".woff2", ".svg", ".webp", ".png") or p.name.endswith("-LICENSE.txt")}
    if bool(film) != bool(captions) or ((poster or webm) and not film):
        raise ValueError("Include a film and its matching captions together")
    garden = False
    if film:
        files["film.mp4"] = film.read_bytes()
        garden = hashlib.sha256(files["film.mp4"]).hexdigest() == GARDEN_FILM
        cover = "film/rosemary.webp" if garden else "assets/garden.webp"
        files["film.vtt"] = captions.read_bytes()
        files["cover.webp"] = (poster or HERE / cover).read_bytes()
        template = template.replace("@@FILM_TITLE@@", "Why did the roses come back?" if garden else "Inkmosphere demo")
        template = template.replace("@@TRANSCRIPT@@", transcript(captions))
        length = duration(film)
        if webm:
            # Allow a few frames of container padding, even across the
            # half-second boundary used for the play button.
            if abs(duration(webm, "vp9") - length) > 0.1:
                raise ValueError("Use the same cut for MP4 and WebM")
            files["film.webm"] = webm.read_bytes()
        minutes, seconds = divmod(math.floor(length + 0.5), 60)
        template = template.replace("@@DURATION@@", f"{minutes}:{seconds:02}")
    if source:
        files["source.zip"] = source_files(source)
    sections = {"film": film, "garden-film": garden, "no-film": not film, "webm": webm,
                "source": source, "no-source": not source}
    for tag, keep in sections.items():
        pattern = rf"<!-- {tag} -->(.*?)<!-- /{tag} -->"
        template = re.sub(pattern, r"\1" if keep else "", template, flags=re.S)

    # Both variants run the same in-memory Blood desk, including when offline.
    paths = [[(x, y - 72) for x, y in e["change"]["points"]] for e in example_events()]
    abi = re.sub(r"^export ", "", read(ROOT / "scripts/opencode/abi.mjs"), flags=re.M)
    example = ROOT / "examples/search"
    original = read(example / "before.mjs")
    fixed = read(example / "search.mjs")
    js = "\n".join(['(() => {', '"use strict"', abi,
                    'const bytes = Uint8Array.from(atob("' + practice() + '"), c => c.charCodeAt(0))',
                    'const openPractice = () => session(new WebAssembly.Instance(new WebAssembly.Module(bytes)).exports, "practice")',
                    "const sample = " + json.dumps(paths, separators=(",", ":")),
                    read(HERE / "page.js"), original.replace("export function", "function"),
                    fixed.replace("export function", "function"), read(HERE / "search.js"), "})()"])
    digest = b64encode(hashlib.sha256(js.encode()).digest()).decode()
    template = (template.replace("@@HASH@@", digest)
                .replace("@@CSS@@", read(HERE / "paper.css") + read(HERE / "search.css"))
                .replace("@@WORKER@@", worker_log())
                .replace("@@LICENSE@@", escape(read(ROOT / "LICENSE")))
                .replace("@@BLOOD@@", escape(read(ROOT / "notices/Blood.txt")))
                .replace("@@JS@@", js))
    needed = set(re.findall(r"@@([\w.-]+)@@", template))
    return template, {key: files[key] for key in sorted(needed) if key not in {"LINKS", "SOCIAL", "REPO"}}, links


def address(name, data):
    mime = {".woff2": "font/woff2", ".svg": "image/svg+xml", ".webp": "image/webp",
            ".txt": "text/plain;charset=utf-8", ".png": "image/png", ".mp4": "video/mp4",
            ".zip": "application/zip", ".vtt": "text/vtt", ".webm": "video/webm"}[Path(name).suffix]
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


def asset_url(name, data):
    # An older cached film must never play with a new track, or vice versa.
    return "assets/" + name + "?v=" + hashlib.sha256(data).hexdigest()[:12]


def presentation(template, project, links):
    """Keep external navigation on Pages and leave the offline copies self-contained."""
    keep = "pages" if project else "offline"
    for tag in ("pages", "offline"):
        template = re.sub(rf"<!-- {tag} -->(.*?)<!-- /{tag} -->",
                          r"\1" if tag == keep else "", template, flags=re.S)
    social = ""
    if project:
        owner, repo = project.split("@")[0].split("/")
        root = f"https://{owner.lower()}.github.io/"
        if repo.lower() != f"{owner.lower()}.github.io":
            root += repo + "/"
        share = asset_url("share.png", (HERE / "assets/share.png").read_bytes())
        social = f"""<link rel="canonical" href="{root}">
  <meta property="og:url" content="{root}">
  <meta property="og:type" content="website">
  <meta property="og:title" content="Inkmosphere — Draw what you mean.">
  <meta property="og:description" content="A whiteboard for you and your coding agent. Try a sketch and follow a bug from a drawing to a tested fix.">
  <meta property="og:image" content="{root}{share}">
  <meta property="og:image:alt" content="The Inkmosphere planet and Nessa Jane’s butterfly writer working on a flowchart.">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta name="twitter:card" content="summary_large_image">"""
    else:
        template = re.sub(r'<a([^>]*?) (?:href="https://[^"]+"|data-doc="[^"]+")>(.*?)</a>',
                          r'<span\1>\2</span>', template, flags=re.S)
    template = template.replace("@@SOCIAL@@", social).replace("@@LINKS@@", links)
    # Remove empty conditional lines without modifying the hashed script.
    markup, script = template.split("<script>", 1)
    return re.sub(r"^[ \t]+\n", "", markup, flags=re.M) + "<script>" + script


def build(args):
    pages = getattr(args, "pages", False)
    project = getattr(args, "project", None)
    if pages and (args.source or not project):
        raise ValueError("A Pages build needs a project reference and excludes source downloads")
    template, files, links = content(args.film, args.captions, args.source, project,
                                     getattr(args, "poster", None), getattr(args, "webm", None))
    if pages:
        files["share.png"] = (HERE / "assets/share.png").read_bytes()
    out = args.out.resolve()
    check_output(out, args.single, files)
    (out / "assets").mkdir(parents=True, exist_ok=True)
    page = presentation(template, project if pages else None, links if pages else "")
    single = presentation(template, None, "")
    for name, data in files.items():
        link = "assets/" + name
        (out / link).write_bytes(data)
        page = page.replace(f"@@{name}@@", asset_url(name, data) if pages else link)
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
    parser.add_argument("--film", type=Path, help="reviewed H.264 MP4 (uses ffprobe)")
    parser.add_argument("--webm", type=Path, help="optional VP9 WebM of the same cut")
    parser.add_argument("--poster", type=Path, help="optional WebP poster for this film")
    parser.add_argument("--captions", type=Path, help="English WebVTT for this take")
    parser.add_argument("--source", type=Path, help="a separately reviewed source ZIP")
    parser.add_argument("--single", type=Path, help="also write a complete, offline HTML file")
    parser.add_argument("--pages", action="store_true", help="create a static GitHub Pages tree without private attachments")
    parser.add_argument("--project", help="owner/repository for the latest release, or owner/repository@ref")
    args = parser.parse_args()
    if bool(args.film) != bool(args.captions):
        parser.error("Use --film and --captions together")
    build(args)
