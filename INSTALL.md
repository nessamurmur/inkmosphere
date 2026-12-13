# Install Inkmosphere for a project

Use the same computer and user account as the coding client. For a connected
desktop, use an already authorized OpenCode project, an image-capable model
and a recent Chromium browser. The recommended test path is Linux x64 with
OpenCode 2.5.1. A standalone sheet works without an account.

**For an agent doing setup**, keep the intended project directory before
entering the Inkmosphere checkout. Work outside the user's project until the
link step. Use the trusted repository and requested release or branch. Do
not create a second conversation, change permissions, install global plugins,
open the microphone or send a test prompt. Respect OS warnings. If access or
a prerequisite is missing, report exactly which one.

## If you have the all-platforms archive

Check its SHA-256 against a trusted release record before extraction.
From the extracted folder use `python3 -IB link.py --project "/path/to/project"`
with Python 3.12. Windows PowerShell users can run
`py -3.12 -IB link.py --project "C:\path\to\project"`. The helper checks
the supplied files and selects the desktop package without downloading
or compiling anything. See the [kit instructions](docs/OFFLINE.md).

## One command from a trusted desktop ZIP

Verify the ZIP against `SHA256SUMS` from the matching release. Extract the
whole folder. From inside `Inkmosphere`, use the row for the host and
replace the example directory with the actual project. The packaged launcher
handles setup without a compiler, Python, package manager or admin rights.

| Host | Command |
| --- | --- |
| Linux | `./inkmosphere install --project "/path/to/project"` |
| Apple silicon Mac | `./Inkmosphere.app/Contents/MacOS/inkmosphere install --project "/path/to/project"` |
| Windows PowerShell | `.\inkmosphere.exe install --project "C:\path\to\project"` |

Use `--dry-run` to see the plan before writing. Leave out `--project PATH`
to install only the local drawing app. The installer checks companion files,
copies the application into a versioned folder in `~/.inkmosphere/versions`
and starts its stdio MCP server just long enough to check all five tools.
It verifies the sample data without opening a user's drawing.

The Windows and Mac packages are cross-builds. Native checks, code signing
and Mac notarization remain open. Never disable OS protections to run a build.
See [platform status](PLATFORMS.md) for Android and iOS.

## One command from a desktop checkout

Use this path when a release has no matching binary. Install dependencies in
the usual approved way first. You need Python 3.12, Go, esbuild on PATH
and Rust with `wasm32-unknown-unknown`. Check [tested versions](portable/VERIFY.md).
The first build retrieves dependencies and two English speech models for
dictation and readback. The ZIP includes both and works offline.
From the root of the trusted checkout, choose the command for the computer
where OpenCode runs. Replace the project path. Use a writable checkout
outside the project as the build creates local files.

| Desktop | Command |
| --- | --- |
| Linux or Apple silicon Mac | `python3 -IB scripts/install.py --project "/path/to/project"` |
| Windows PowerShell | `py -3.12 -IB scripts/install.py --project "C:\path\to\project"` |

The script picks the desktop CPU and builds with the Python interpreter
you used to launch it. Windows doesn't need Bash or WSL. Linux x64 has
been run end to end. Package checks and simulated platform selection
do not establish a native Windows or macOS install.

Add `--dry-run` to see the target and proposed link without building or
downloading. A build checks for the Rust WebAssembly target before it
fetches the speech models. With a rustup-managed toolchain the command
to add it is `rustup target add wasm32-unknown-unknown`. Follow your
normal approval policy before changing development tools.

This runs the same native installer as the packaged ZIP. For a local release ZIP
you can instead pass `--archive PATH --sha256 EXPECTED_HASH`, with the
64-character digest from the trusted release. The script never signs in,
downloads a launcher from a moving branch or pipes a remote script to a shell.

## Check the result

1. Record the exact installed launcher path printed by setup. Run that
   launcher with `--version`. The installer checks sample data and tools.
   A visual check needs the browser.
2. Close any standalone launcher. Restart OpenCode if necessary and resume
   the **same** project conversation. Check `/mcps` and run `/paper sample`.
   The sheet shows Client → API → Worker. Press Space to play its arrows.
   Opening paper never sends. Use `/paper stop` in this chat to close it.
3. When you want an answer, use `/paper` for your regular sheet. Hold
   **Shift+V** to talk to that chat. Release V with Shift still down to send
   the words and current picture. Hold **V** alone for a private draft.
   [The project guide](portable/PROJECT.md) covers retries, corrections and
   proposals. A user keeps a preview with **Ctrl+K** or discards it with **Esc**.

## What changes, and how to undo it

Linking creates **one** project file, `.opencode/plugins/inkmosphere.js`.
OpenCode [discovers project plugins](https://opencode.ai/docs/plugins/).
It can also load the link in subdirectories. Choose the narrowest suitable
root. The file points to this local build and contains no home path or
conversation ID. Leave it out of commits. Setup leaves `opencode.json(c)`,
approvals and global configuration alone.

If a plugin already exists, avoid adding a second one. A conflicting
link, separate Inkmosphere MCP server or existing Inkmosphere reference
needs review. Check for additional inherited or disabled definitions.
A collision never authorizes the installer to replace someone else's file.

Run the same installed launcher with `unlink --project "/path/to/project"`
and restart OpenCode to disconnect. This removes only an exact match for
the managed file. It preserves settings, papers, the sample and other links.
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
installer. An interrupted switch can leave a hidden staging folder with
an inactive copy called `previous`. If another program wrote a file during
the switch, compare both copies before changing anything. Neither staging
file has a plugin extension. Keep your paper data and backups.
