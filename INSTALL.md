# Install Inkmosphere

Use the package or checkout at the requested version. A website link to the
latest release does not update an existing project. Check the **installed
executable** with `--version` after setup. If a release is source-only,
read that tag’s instructions and report any missing prerequisites before
reusing an older copy.

## One command from a trusted desktop ZIP

For **Linux x64** choose the regular `Linux-x64.zip` asset, verify its hash
against the release's `SHA256SUMS`, and extract the entire folder. The
native app includes its Gleam runtime and speech model. Open
`./inkmosphere` directly or choose a setup command below. Installation
needs Python 3.11 or newer. No compiler or browser is needed with the ZIP.

| What you want | Run in the extracted Inkmosphere folder |
| --- | --- |
| Desktop app only | `./inkmosphere install` |
| App and one OpenCode project | `./inkmosphere install --project "/path/to/project"` |
| App, ChatGPT Desktop and Codex CLI on this computer | `./inkmosphere install --codex` |
| All three clients | `./inkmosphere install --project "/path/to/project" --codex` |

Add `--dry-run` to inspect the plan. If the extractor removed execute
permissions, run `python3 -IB install.py` with the same options. Setup
copies verified files to `~/.inkmosphere/versions`, checks a disposable
stroke and the local MCP catalog, and adds an application-menu entry.

Use Wayland or X11. Voice needs PipeWire's `pw-record` or ALSA's
`arecord`. If glibc or other system libraries are too old for a binary,
build it on the target system. See [Linux requirements](NATIVE.md).

## One command from a desktop checkout

From a trusted checkout on Linux x64, use a C toolchain, Python 3.12, Rust
and Cargo, Gleam and Erlang/OTP 27 or newer. Run from the repository root.
The first build downloads the locked libraries and verified offline speech
assets. Pick the same options as the ZIP installer.

```sh
python3 -IB scripts/install.py --project "/path/to/project"
python3 -IB scripts/install.py --codex
```

Run just the command you need. Omit both options for the drawing app alone.
Add `--dry-run` to check build prerequisites without downloading. For a
verified prebuilt ZIP from the matching version, pass `--archive PATH`
and `--sha256 EXPECTED_HASH`. The [Linux build guide](NATIVE.md#build-from-source)
has the development commands.

## Check the result

Open **Inkmosphere** from the applications menu for a personal paper.
**Shift+H** shows the controls. **Ctrl+O** opens named papers or saves a
named copy. For a connected window, close the standalone paper first.

- **OpenCode** — Restart it in the linked project. Return to your chat,
  check `/mcps`, then enter `/paper`. Use `/paper Planning` for a separate
  paper with a name. `/paper stop` disconnects.
- **ChatGPT Desktop and Codex CLI** — Restart the client on the same Codex
  host. Ask it to open an Inkmosphere paper. `codex mcp get inkmosphere`
  checks registration from the CLI. See [the connection guide](CONNECT.md)
  for direct and clipboard sharing.
- **Any image-capable chat** — Use **Ctrl+Shift+C** on the paper, then
  paste the PNG. Check the contents before submitting.

## What changes, and how to undo it

`--project` creates one managed `.opencode/plugins/inkmosphere.js` in
the given project. `--codex` adds the Inkmosphere MCP entry to the local
Codex configuration. Without those options setup leaves clients alone.
Use the installed launcher with `unlink --project PATH` or `unlink --codex`
to remove that exact managed entry. Restart the affected client. Unlinking
keeps your application, drawings and other settings.

**For an agent doing setup**, remember the requested project before
switching directories. Keep the checkout outside that project. Only link
the clients the user requested. Preserve disabled and custom definitions.
Never sign in, use the microphone, inspect an existing paper, submit a
prompt or publish anything during installation.

## Upgrade one project

Close paper in that project with `/paper stop`. Use the **same install
command** from the newer package or checkout. Native `install --dry-run
--project PATH` shows whether the project link can be upgraded. The
Python dry run only previews the build and destination.

The installer checks for an exact managed plugin, an earlier build number
and a matching launcher fingerprint in your local versions folder. It
checks the new app before switching the link. Reinstalling the same build
is safe. Your other projects, old installation and drawings stay in place.
Restart OpenCode and resume the original conversation.

For a changed plugin, missing original app, different CPU, downgrade or
different build of the same version, setup stops. Review the existing
file. If it is the unmodified link you intend to remove, use the previous
launcher’s `unlink --project PATH` before installing. Keep the version
folder while any other project uses it.

If interrupted during the switch, check the plugin and retry the same
installer. An interrupted switch can leave a hidden file ending in
`.previous`. If another program wrote a file during the switch, compare
both copies before changing anything. Keep your paper data and backups.

## Other desktop packages and offline kits

The browser edition remains available on Linux x64 as `Linux-x64-Portable`
for phone pairing and read-aloud. Other Linux architectures, Apple silicon
macOS and Windows also use the [portable build](portable/VERIFY.md).
Use `--portable` to choose it from a Linux x64 checkout. This route needs
Go, esbuild, Rust's `wasm32-unknown-unknown` target and Chromium. Native
runs and signing on Windows and macOS remain unverified.

| Browser package | OpenCode command |
| --- | --- |
| Linux | `./inkmosphere install --project "/path/to/project"` |
| Apple silicon Mac | `./Inkmosphere.app/Contents/MacOS/inkmosphere install --project "/path/to/project"` |
| Windows PowerShell | `.\inkmosphere.exe install --project "C:\path\to\project"` |

See [the offline kit](docs/OFFLINE.md) to choose a package from an extracted
all-platforms archive. Use [platform status](PLATFORMS.md) for device coverage.
