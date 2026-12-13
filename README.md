# Inkmosphere

**Digital paper for you and your coding agent.** Sketch a system, play its arrows and talk through a change. Take the drawing into the project conversation where you already agreed on the constraints.

![Draw what you mean. A pencil sketches a loop between three boxes while the smiling Inkmosphere planet looks over the page.](docs/cover.webp)

[Install](INSTALL.md) · [First drawing](portable/START-HERE.md) · [Connect a project](portable/PROJECT.md) · [Platforms](PLATFORMS.md) · [Release notes](CHANGELOG.md) · [Contribute](CONTRIBUTING.md) · [MIT](LICENSE)

## Ask your coding agent to set it up

Give an agent with access to this repository and your desktop a single prompt.

> Install Inkmosphere for my user account using [INSTALL.md](INSTALL.md). Connect only this OpenCode project. Upgrade an intact managed link if present. Preserve my settings and permissions, check the sample and MCP tools, and tell me how to open it in this chat. Don’t sign me in, start the mic or send a prompt.

The [desktop installer](INSTALL.md#one-command-from-a-desktop-checkout) chooses the target for Linux, Windows or Apple silicon. With a verified desktop ZIP, the agent can run the extracted launcher with `install --project "/path/to/project"`. Use the path of the project you're working on. Then reopen **that same chat** and type `/paper sample`. To draw without an agent, open the standalone sample below.

## Try one change

Suppose an invoice fails. Should the next receipt have to wait? Draw **Client → API → Worker** and write *retry 3×, wait 2s* next to the worker. In the conversation, keep your earlier constraint about an in-memory queue. Now you can point to the rule instead of describing the whole system again.

**Looking for a build?** Check **Releases** for your [system and architecture](CHANGELOG.md) and verify a ZIP against `SHA256SUMS`. If the version is source-only, use the [desktop installer](INSTALL.md#one-command-from-a-desktop-checkout).

**Already have a desktop package?** Extract it with its `speech` folder and follow the [two-minute guide](portable/START-HERE.md). On Linux, start with `./inkmosphere --sample`. Run without `--sample` for your own blank sheet.

1. **Press Space** to follow the request. Draw with the left button, pan with the middle one and zoom with the wheel. The paper has no toolbar.
2. **Choose what to show.** Press **R** and drag around the worker and the note, or leave the whole sheet in scope. Changing the scope clears an earlier voice note.
3. **Talk directly to your project.** With the [desktop OpenCode plugin](portable/PROJECT.md#talk-directly-to-one-opencode-chat), open `/paper sample` in your existing chat instead of starting the launcher yourself. Hold **Shift+V** and say “Please implement the retry policy and run the tests.” Release V while holding Shift. The words and the current picture go to that chat together.
4. **For a private draft**, hold just **V**. Release to transcribe English locally. Press **T** to hear it before sharing. **Ctrl+Enter** submits the draft on linked paper. In any desktop window, **Ctrl+Shift+Enter** copies a captioned picture you can inspect and attach yourself.
5. **Listen for a question.** If the agent offers a short reply on paper, press **A** to hear it. **Esc** stops playback. Hold Shift+V to answer. Desktop and Android include an offline English voice. You can also [use Kokoro or Ming on your host](portable/PROJECT.md#use-a-local-voice-server-for-replies).
6. **Check the result.** Ask why the receipt can proceed. Inspect the actual diff and run the tests. The [included worker](examples/worker/README.md) demonstrates one answer.

**Ask your agent to draw back.** On linked paper, say “Draw an arrow from retry back to the worker.” A proposed stroke appears in teal. **Ctrl+K** keeps it as ordinary ink, **Esc** discards it and **Ctrl+Z** undoes a kept change. You can also [circle one connector to request motion](portable/PROJECT.md#review-a-canvas-proposal).

**Prefer to keep drawing?** Hold the right mouse button and trace a large ✓ to keep a visible proposal. Drag left with the same button to dismiss it. Try the [keyboard-free walkthrough](portable/PROJECT.md#review-without-a-keyboard) with a mouse or touchscreen.

**Use Android in the same chat.** With [one paired phone and a Linux host](portable/PROJECT.md#open-linked-paper-on-android), run `/paper phone sample` in OpenCode. Drag three fingers down, speak, turn right and lift. Review the returned ink on the phone. A three-finger ✓ keeps it. Swipe three fingers left to dismiss it.

Drawing, playback and English dictation work offline on desktop and Android. Bring your own image-capable coding client. Standalone phone paper uses the system picture chooser. A picture alone cannot bring an edit back.

## Start from source

**Run the example first.** From the repository root, Python 3.12 is enough. The receipt finishes immediately and the invoice succeeds after three retries. No model, account or external service is needed.

```sh
python3 examples/worker/demo.py --real-time
python3 -B scripts/check.py
```

**Build the desktop app on Linux x64.** Use Rust with rustup, Go, Python 3.12, esbuild, unzip and a recent Chromium browser. The first build downloads dependencies and two local speech models for dictation and readback. See the [tested tool versions and other targets](portable/VERIFY.md).

```sh
rustup target add wasm32-unknown-unknown
python3 -IB portable/build.py linux/amd64
unzip portable/dist/Inkmosphere-Linux-x64.zip -d portable/dist/try
portable/dist/try/Inkmosphere/inkmosphere --sample
```

Keep the terminal open. If the browser does not start, add `--no-open` and open the printed private link on this computer. Keep that link and your journal private. A journal retains erased ink for Undo. Share a snapshot. [How data moves](PRIVACY.md)

## What runs where

Linux x64 has the most end-to-end coverage. The [platform matrix](PLATFORMS.md) separates running, emulated, built and untested paths.

| Target | Current route |
| --- | --- |
| Linux x64, ARM64, ARMv7, x86 | [Desktop builds](portable/VERIFY.md). The additional architectures were exercised under emulation. |
| Windows x64, ARM64, x86 and macOS Apple silicon | [Cross-built packages](portable/VERIFY.md). Native execution and signing remain open. |
| Android 11+ | [Test APK and touch instructions](portable/android/README.md). Physical hardware checks remain open. |
| iOS 17+ | [Xcode project](portable/ios/README.md). Requires an Apple build and device testing. |

If your Linux package has a `runtime` folder, see the [original native Linux guide](NATIVE.md). It has its own commands, storage and test suite. Keep its files separate.

## Make it yours

- [Fork and contribute](CONTRIBUTING.md) or [run the formal models and property tests](proofs/README.md).
- Explore [two real project exercises](proofs/opencode/CONVERSATIONS.md) and [the worker model](examples/worker/README.md).
- [Build the offline landing page](site/README.md) with the same example ink and arrow renderer.
- Read the [community guidelines](CODE_OF_CONDUCT.md) and [security policy](SECURITY.md).

Inkmosphere is available under the [MIT License](LICENSE). Retain the license and copyright notice with copies. Bundled dependencies, typefaces and speech assets have [separate notices](NOTICES.md).
