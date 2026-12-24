# Install Inkmosphere

Use the package or checkout at the requested version. A website link to the
latest release does not update an existing project. Check the **installed
executable** with `--version` after setup. If a release is source-only,
read that tag’s instructions and report any missing prerequisites before
reusing an older copy.

## One command from a trusted desktop ZIP

For **Linux x64** choose the regular `Linux-x64.zip` asset, verify its hash
against the release's `SHA256SUMS`, and extract the entire folder. The
native app includes the Blood installer and offline speech model. Open
`./inkmosphere` directly or choose a setup command below. The extracted
app works without Python, a compiler or a browser.

| What you want | Run in the extracted Inkmosphere folder |
| --- | --- |
| Desktop app only | `./inkmosphere install` |
| ChatGPT Desktop and Codex CLI on this computer | `./inkmosphere install --codex` |
| Claude Code | `./inkmosphere install --claude-code` |
| Claude Desktop | `./inkmosphere install --claude-desktop` |
| One OpenCode project | `./inkmosphere install --project "/path/to/project"` |

Combine flags to connect several clients. If you previously linked an
OpenCode project and now want ChatGPT Desktop, run **only**
`./inkmosphere install --codex` from the new package. That leaves the
OpenCode project as it was. No separate uninstall is needed.

Add `--dry-run` to inspect the plan. If the extractor removed execute
permissions, run `chmod u+x ./inkmosphere` before the command. Setup
copies verified files to `~/.inkmosphere/versions`, checks a disposable
stroke and the local MCP catalog, and adds an application-menu entry.

Use Wayland or X11. Voice needs PipeWire's `pw-record` or ALSA's
`arecord`. If glibc or other system libraries are too old for a binary,
build it on the target system. See [Linux requirements](NATIVE.md).

## One command from a desktop checkout

From a trusted checkout on Linux x64, use [Blood 0.0.20](NATIVE.md#build-from-source),
Clang 19, wasm-ld 19, GTK 3, Bash and Python 3.12. Run from the repository root.
The first build downloads the locked libraries and verified offline speech
assets. Pick the same options as the ZIP installer.

```sh
python3 -IB scripts/install.py --codex
python3 -IB scripts/install.py --claude-code
python3 -IB scripts/install.py --claude-desktop
python3 -IB scripts/install.py --project "/path/to/project"
```

Run just the command you need. Omit the connection flags for the drawing app alone.
Add `--dry-run` to check build prerequisites without downloading. For a
verified prebuilt ZIP from the matching version, pass `--archive PATH`
and `--sha256 EXPECTED_HASH`. The [Linux build guide](NATIVE.md#build-from-source)
has the development commands.

## Check the result

Open **Inkmosphere** from the applications menu for a personal paper.
**Shift+H** shows the controls. **Ctrl+O** opens named papers or saves a
named copy. For a connected window, close the standalone paper first.

Restart the client you linked. In a local conversation, use the matching
entry point. See [Connect a chat](CONNECT.md) for recovery and sharing.

| Client | Start a paper |
| --- | --- |
| ChatGPT Desktop | In the local Codex workspace, type `@paper`, select **Paper**, then send. |
| Codex CLI | Type `$paper` or pick **Paper** under `/skills`. |
| Claude Code | Enter `/paper` or `/paper Planning`. |
| Claude Desktop | Ask “Open an Inkmosphere paper.” Allow the local tool when prompted. |
| OpenCode | In the linked project, check `/mcps` and enter `/paper`. Use `/paper stop` to disconnect. |

If a setup report mentions only five tools, check the chosen client.
ChatGPT Desktop, Codex CLI and Claude need **six** tools from
`mcp --desktop`, including `open_paper`. OpenCode uses the five shared
tools and its own plugin.

## What changes, and how to undo it

| Flag | Settings and files for your account |
| --- | --- |
| `--codex` | `config.toml` and `skills/paper/` in `$CODEX_HOME` or `~/.codex` |
| `--claude-code` | `~/.claude.json` and `~/.claude/skills/paper/`. With `CLAUDE_CONFIG_DIR`, both `.claude.json` and `skills/paper/` live there. |
| `--claude-desktop` | `Claude/claude_desktop_config.json` in `$XDG_CONFIG_HOME` or `~/.config` |
| `--project PATH` | `.opencode/plugins/inkmosphere.js` in that project |

Close the selected client before changing its settings. The installer
preserves other entries. It reformats Claude JSON when the Inkmosphere
entry changes. Run the same version’s launcher with `unlink` in place
of `install`, for example `./inkmosphere unlink --claude-code`, to
remove just that connection and its managed skill. Your drawings and app
stay in place. With no flags, installation leaves clients alone.

**For an agent doing setup**, use only the requested flags. An existing
project link never selects a client for a new installation. If the choice
is unclear, ask which client to link. Verify the installed version and
the client’s tools and skill before reporting success. Give the start
instruction for that client only. Preserve disabled and custom definitions.
Keep the checkout outside the requested project. Never sign in, use the
microphone, open an existing paper, submit a prompt or publish anything
during installation.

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
Blood, Clang 19, wasm-ld 19, Zig, esbuild and a supported browser. Build these
archives from Linux x64. Native Windows and macOS runs remain unverified.

| Browser package | OpenCode command |
| --- | --- |
| Linux | `./inkmosphere install --project "/path/to/project"` |
| Apple silicon Mac | `./Inkmosphere.app/Contents/MacOS/inkmosphere install --project "/path/to/project"` |
| Windows PowerShell | `.\inkmosphere.exe install --project "C:\path\to\project"` |

See [the offline kit](docs/OFFLINE.md) to choose a package from an extracted
all-platforms archive. Use [platform status](PLATFORMS.md) for device coverage.
