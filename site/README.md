# Inkmosphere website

[Visit the site](https://nessamurmur.github.io/inkmosphere/) · [Watch the demo](https://nessamurmur.github.io/inkmosphere/#film) · [Try the search example](../examples/search/README.md)

The page follows [Nessa Jane’s garden](https://blog.nessajane.tech/brand-kit/).
Silver and black follow the reader’s theme until they switch the paper
color. Oxblood marks links, plum marks visited reading links, and emerald
marks focus. The hand-drawn underline and small drop point to the
[Blood language](https://blood-lang.org/). The butterfly writer and the
Inkmosphere planet share a diagram in the new illustration. See the
[credits and font notices](../NOTICES.md).

## Build locally

Use Python 3.12, [Blood 0.0.20](https://github.com/anomalyco/blood/releases/tag/v0.0.20),
Clang 19 and wasm-ld 19. Run these commands from the repository root.
Blood fetches the locked dependencies on the first build.

```sh
work=$(mktemp -d)
python3 -B site/build.py --out "$work/site" --single "$work/Inkmosphere.html"
python3 -B site/test_build.py
node --test examples/search/search.test.mjs
```

Open the single HTML file in a modern browser. To check the folder
through HTTP, run `python3 -m http.server --bind 127.0.0.1 --directory "$work/site" 8000`
and open `http://127.0.0.1:8000/` on the same computer. Stop with Ctrl+C.
Neither build needs an account or makes requests to third-party services.
The standalone file embeds its assets and omits outbound navigation.

- The [practice sheet](../paper/practice) runs the portable editor’s
  [motion and review code](../paper/browser) as Blood compiled to
  WebAssembly. Strokes stay in memory until refresh. Try **Play arrows**,
  **Try a reply**, **Discard**, **Undo** and **Save PNG**. A large right-button
  check mark keeps a suggestion. A right-button drag left discards it.
  Buttons are also available for touch and keyboard. This page has no
  connected agent, microphone or journal.
- The [Python example](../examples/worker/README.md) supplies the retry
  times at build time. The receipt is processed while the invoice waits.
- The [garden search](../examples/search/README.md) uses both versions of
  the actual search function. The page supplies local data and a deliberate
  delay. Anyone can reproduce the race and check the fix without a client.
- The page uses local Latin WOFF2 files from Fontsource. Inter variable
  5.3.2 is for reading, Inter Tight 600 5.3.1 for headings and IBM Plex
  Mono 400 5.3.2 for code. Their OFL notices ship with the page.

## Rebuild the published site and film

The reviewed MP4 and WebM live on the separate `gh-pages` branch. The source
checkout holds the [captions](film/rosemary.vtt) and [poster](film/rosemary.webp).
WebVTT scene notes supply visual descriptions in the transcript.
To reproduce this edition, use the following commands with Git, ffprobe
and a fresh working directory. The same files are available as
[MP4](https://nessamurmur.github.io/inkmosphere/assets/film.mp4) and
[WebM](https://nessamurmur.github.io/inkmosphere/assets/film.webm).

```sh
work=$(mktemp -d)
git fetch origin gh-pages
git show FETCH_HEAD:assets/film.mp4 > "$work/film.mp4"
git show FETCH_HEAD:assets/film.webm > "$work/film.webm"
echo "5c0a6cd6f9ac19ab0abddf90c025800c8d634c25204af8888b1d2868e8bf3b4f  $work/film.mp4" | sha256sum -c -
echo "2e383a0ac5e2cc8e9a6194660f46314b92c712297aec1bfd108119b9b0fd37f3  $work/film.webm" | sha256sum -c -
python3 -B site/build.py --pages --project nessamurmur/inkmosphere \
  --film "$work/film.mp4" --webm "$work/film.webm" --captions site/film/rosemary.vtt \
  --poster site/film/rosemary.webp --out "$work/pages" --single "$work/watch.html"
```

`--project owner/repository` links to the guides on `main` and uses
`/releases/latest` in the download link and install prompt. A stable GitHub
Release must exist. To pin it, append `@vMAJOR.MINOR.PATCH` to the project.
A branch reference links to its guide without advertising a release.
Pins select the setup, connection and platform guides. The walkthrough,
models and verification report describe this website’s examples and stay
on `main`, including when the release predates them.

For a build without the film, omit all four media options. The play link
then leads to the worked example. With a reviewed H.264 MP4, supply its
English WebVTT file. Optionally include a VP9 WebM fallback from the
same cut. The builder compares the ffprobe durations before rounding for
the play button, allowing 100 ms for differences in container padding. The
garden recording is identified by its SHA-256 in [build.py](build.py).
For a replacement take, check the credits, transcript, poster, digest and
timings against the final cut. A different film gets a generic player.
Review the rights to all media before distributing it.

**Publish only the generated Pages folder.** Its root contains `.nojekyll`,
`index.html` and `assets/`. The version on each asset URL changes with its
content. Keep the branch independent of the source checkout. After a Pages
deployment, verify the public page, links, captions, seeking and downloads.

A local build can include a [reviewed source ZIP](../docs/RELEASE.md) using
`--source FILE.zip`. Pages mode excludes this option. Use a fresh output
directory when changing attachments and a new filename for `--single`.
Treat single-file copies like copies of every attachment they contain.

## How the recording was made

**Why did the roses come back?** runs for 1 minute 40 seconds. It is an
edited demonstration of a staged project on Linux x64. The recording uses
the native Inkmosphere 0.6.0 window and OpenCode 2.5.1. The two selected
regions on the page are the actual shared PNGs. Scripted mouse and keyboard
actions drive the desktop. Sound generated the English narration. The two
spoken requests also went through the packaged offline recognizer using a
test audio input. The second transcript ends in “to” where the voice says
“too”. Captions follow the voice.

Codex inspected the first selection and supplied a stroke around the late
result. After accepting the stroke, the operator crossed out the update
and shared a second selection. Codex supplied the code edit. The recorded
run replays those responses through a local provider with the OpenCode tools
and a disposable copy of the search project. The drawing preview, file
edit, test runs and browser behavior are real. The conversation and test
cards summarize the exchange and results. Timing is compressed. This does
not demonstrate a live provider account or physical pen and microphone.

## Check the build

Use Python Playwright and Chromium for the browser checks. Pass `--chromium`
to select a different Chromium executable. Skip `--film` for a build without
this recording. For a local source download, add `--source FILE.zip` to check
that download as well.

```sh
python3 -B site/test_practice.py "$work/watch.html" --film "$work/film.mp4"
python3 -B scripts/check.py
```

These checks block external resources, exercise the real paper and compare
the exported PNG. They try both clipboard outcomes through a stand-in
clipboard. They also check the tabs, late results, clearing the field,
theme, narrow screens, playback, captions and exact downloads. To compare
twelve canvas snapshots, add `--reference PREVIOUS.html`. The
[packaged comparison](../proofs/packaged/README.md) aligns both canvases
to one display scale for browsers that round mouse positions to whole pixels.

Before publishing an update, check these claims against the release.

| Page | Check against |
| --- | --- |
| Platform labels and hardware gaps | [Platform coverage](../PLATFORMS.md), download contents and signing status |
| Package commands and launch instructions | [Install](../INSTALL.md), [connection guide](../CONNECT.md) and [portable desktop](../portable/START-HERE.md) |
| Drafting, sharing and reviewing | [Native controls](../NATIVE.md), [privacy guide](../PRIVACY.md) and both actual snapshots |
| Language and verification | [Blood models](../paper/models/README.md) and [verification results](../proofs/RESULTS.md) |

Check the release link and each setup in both themes. No command should be
available until the visitor chooses a setup. Test the selection with the
keyboard. Verify the player and transcript remain reachable from `#film`.
The deployment uses no analytics, remote font service or client credentials.
