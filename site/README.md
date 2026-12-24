# Build the Inkmosphere landing page

Use Python 3.12, [Blood 0.0.20](https://github.com/anomalyco/blood/releases/tag/v0.0.20),
Clang 19 and wasm-ld 19. The first build fetches the locked Blood packages. Both the
site and the single-file copy work offline after building.

```sh
python3 -B site/build.py
```

Open `site/dist/index.html` in a current browser. Where local file navigation
is unavailable, run `python3 -m http.server --bind 127.0.0.1 --directory site/dist 8000`
and open `http://127.0.0.1:8000/` on the same computer. Stop it with Ctrl+C.
The [practice sheet](../paper/practice) uses a local example and the
[portable editor's motion and review code](../paper/browser) in one WebAssembly module.
It is independent of the blank desktop paper. Draw, play, undo and
download a PNG locally. It keeps strokes in memory and has no dictation,
storage, agent or automatic submission. The project example illustrates the
included Python worker. The optional film uses a scripted MCP preview.
On the example, choose **Try a reply**. The local practice panel uses
the application's check mark recognition. Right-drag about 50 pixels
down and right, then 120 right and up to keep the suggested arrow.
Right-drag left to discard. The controls outside the example work with
touch and keyboard too.

To test the practice gestures and setup choices with Linux Chromium and
Python Playwright, pass the offline HTML generated with `--single` to
`python3 -B site/test_practice.py /path/to/paper.html`. This checks the
visible prompt and command without writing to your clipboard.

## Prepare a project site for GitHub Pages

Replace `owner/project` with the repository that publishes the releases.
Use a fresh output directory outside the checkout.

```sh
python3 -B site/build.py --pages --project owner/project --out ../paper-site
python3 -B site/test_build.py
```

The **Latest release** link and install prompt follow GitHub's `/releases/latest`.
Publish a stable GitHub Release before using this link. A Git tag alone
won't update it. The setup guide links to `INSTALL.md` on `main`.

To pin a release, use `--project owner/project@vMAJOR.MINOR.PATCH` with
its published tag. A branch such as `owner/project@main` links only to
that branch's guide.

Optionally pass `--film` and `--captions` together. Review the actual frames
and captions for public use. Pages mode rejects `--source`. It includes
`.nojekyll` and relative asset paths so the site also works under a project
subdirectory. Check the setup prompt, practice sheet, film and licenses there.
The optional single-file preview keeps the prompt but has no outbound links.
Before you choose a setup, neither the prompt nor the command should be
available. Check both copy buttons after each choice. OpenCode links one
project with `--project`. ChatGPT Desktop and Codex CLI use `--codex`.
Claude Code uses `--claude-code` and Claude Desktop uses `--claude-desktop`.
Those last three choices require Linux x64. The app-only command has no
client flag. Check that every prompt asks for verification of the installed
version and that the launch instructions match the selected client.

Only the contents of `paper-site` belong in the root of a separate `gh-pages`
branch with its own history. Never publish the checkout or a release archive
as the website. When authorized, follow the
[GitHub Pages branch instructions](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)
and verify the public URL. A private project can have a public website.
Visitors still need repository access to install a private preview.

## Add a reviewed film and source download

Create a [clean source archive](../docs/RELEASE.md) separately. Use an English
WebVTT file matching the exact narration. To build a folder and a single
portable HTML file from the same inputs, run the following with your own files.

```sh
python3 -B site/build.py --film /path/to/film.mp4 --captions /path/to/film.vtt \
  --source /path/to/Inkmosphere-source.zip --single /path/to/Inkmosphere.html
```

Omit both video inputs to show the example link instead. Omit `--source` for
build instructions without a download. Use `--out` for a fresh destination
when changing the attachments, and a new filename for `--single`. The builder
rejects a folder with leftover attachments. Run `python3 -B site/test_build.py`
to check both variants, attachment handling and the local script digest.
Use `python3 -B site/test_practice.py FILE.html --source SOURCE.zip` to
exercise the practice sheet and verify the browser downloads the exact ZIP.
Review any ZIP before including it. A single-file preview embeds all requested
media and downloads, so treat that HTML as a copy of its attachments.

Keep captions, rights and platform claims current. Local font files and their
notices are in `assets`. The site uses the Latin weight files for DM Sans and
Caveat, and the Latin full-variable file for Fraunces, from Fontsource.
[Project notices](../NOTICES.md) apply. No analytics, remote fonts, live
credentials or deployment configuration are required.
