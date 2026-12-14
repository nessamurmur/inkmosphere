# One drawing across five platforms

## Native Linux desktop

The Linux x64 app uses Rust and Iced with a bundled Gleam/OTP journal worker.
The window, clipboard, pan and center actions ran on X11 and a nested Wayland
desktop. The app was installed in a disposable user profile and launched from
its desktop entry. A private PipeWire graph provided synthetic English speech.
The Wacom One bindings accept two Linux stylus button codes or their mouse
equivalents. Physical pen position, driver mapping, microphone hardware and
screen readers remain unverified.

OpenCode 2.5.1 delivered a selected region and transcript to a local scripted
provider. The Codex CLI and the backend bundled with ChatGPT Desktop exposed
the registered tools and exercised a one-shot request in isolated profiles.
Claude Code expanded `/paper Planning` and delivered a selection with a
local scripted provider. A signed-out Claude Desktop read its registration.
The configured server was tested separately. No paid or signed-in model
conversation was tested.

## Paper and voice

The [portable build](portable/VERIFY.md) uses Rust for paper events, cropping and proposals. The same WebAssembly module runs inside a local browser window, Android WebView or an iOS WKWebView. The desktop launcher owns the linked journal and stdio MCP endpoint. [Paired Android](portable/PROJECT.md#open-linked-paper-on-android) can open this journal on Linux. Standalone phone paper hands a picture to the system chooser.

| Package | Observed | Still open |
| --- | --- | --- |
| Linux x64 | Ran the extracted app through xdg-open, Chromium, X11, synthetic input, clipboard and MCP. Resumed an OpenCode terminal chat with a local model. Tested reply playback with the bundled voice, Kokoro on CPU and Ming on GPU. | Physical mic, pen and Wayland. |
| Linux ARM64, ARMv7 and 32-bit x86 | Ran the Linux binaries under QEMU user mode with the browser on x64. | Native hardware and compatible browser on each target. |
| Windows x64, ARM64 and 32-bit x86 | Built PE executables, checked architecture, bundled example and command paths. | Run on each OS and CPU, check browser launch, permissions and clipboard. |
| macOS Apple silicon | Built an ARM64 Mach-O application bundle, checked its target and property list. | macOS execution, microphone in the browser, signing and notarization. |
| Android 11+ | Installed a test-signed APK in an Android 15 emulator. Used WebView, simulated touch and synthetic speech to submit to OpenCode on Linux and review a stroke. Captured a private draft and paired replies with Grace, Kokoro and Ming. Replayed the standalone chooser in Chromium. | Physical device, wireless debugging, TalkBack, microphone, stylus and chosen-chat attachment. |
| iOS 17+ | Prepared an Xcode project. Parsed Swift and project files. Ran the JS resources with simulated speech, storage, VoiceOver flag and chooser. | Xcode build, Apple on-device speech, signing, real gestures, VoiceOver, Pencil and chosen-chat attachment. |

On mobile, the accessibility surface offers separate Start recording, Stop recording, Cancel recording and Share with agent commands. Touch exploration or VoiceOver disables the app's finger gestures. Test on a physical device before relying on those mappings. The desktop packages use a Chromium-compatible browser with WebAssembly and local microphone support. Availability of such a browser on a 32-bit system is a separate requirement.

## Earlier native adapters

These results apply to the original Linux app and native mobile library experiment.

| Target | Evidence for these adapters | What remains |
| --- | --- | --- |
| Linux x86-64 | Packaged app run on X11 with simulated mouse and keyboard. Active Codex conversation used the stdio MCP tools. Touch events simulated in tests. | Physical pen, touch hardware, Wayland and a signed-in standalone Codex CLI. |
| macOS arm64 | Shared library built | Exercise the desktop window, Command shortcuts and pasteboard. Adapt the data directory, package the sheet runtime and test signing and permissions. |
| Windows x86-64 | Shared library built | Use a per-user directory with private access, native startup and locking, and a Windows sheet runtime. Test path quoting, clipboard and pointer input. |
| Android arm64 | Rust and JNI static archive built. AAPT2 linked resources and D8 compiled the Java code. Android 15 Robolectric simulation on Linux drove the Activity, native graphics, host JNI, journal, chooser intent and PNG provider. | Link the NDK shared object, assemble and install the APK. Test actual multi-touch, pen rejection, resume and image delivery to an existing chat. |
| iOS arm64 | Shared library built | Map UIKit or Pencil input to the same surface, draw paths in a native view and present a system share sheet. Verify on a device. |

## Rebuild the shared code

The [Rust target list](https://doc.rust-lang.org/rustc/platform-support.html) describes the standard libraries. With the listed targets installed for the same Rust version, run from the checkout

```sh
cargo test --locked -p inkmosphere-core -p inkmosphere-mobile
for target in aarch64-apple-darwin x86_64-pc-windows-msvc aarch64-linux-android aarch64-apple-ios
do
  cargo build --locked -p inkmosphere-mobile --lib --target "$target"
done
```

This builds an rlib for each architecture. It skips Iced, clipboard drivers, the executable and the Gleam build script.

## Where to connect a host

The desktop OpenCode plugin adds `/paper` for direct prompts and `/ink` for manual requests. Both use the same packaged `inkmosphere mcp` process as Codex. Chat IDs stay in the plugin. In the Linux x64 replay OpenCode 2.5.1 received a transcript and a PNG in one user turn. Its own tools edited a disposable worker, proposed a return arrow and animated a circled connector. That provider was scripted. A separate Android emulator check used local Qwen, synthetic speech and an earlier instruction specifying where to draw. Review the result before Keep. Models can miss the target.

- `core/src/paper.rs` validates events, replays history and rejects stale or conflicting edits. Store signed world points. The in-process mobile journal writes the same checksummed events. Its tests cover torn appends, retry after a lost acknowledgement and Undo. The Linux runtime retains its supervised writer.
- `interaction.rs` converts between screen and sheet coordinates. The host maps gestures to intents. `contact.rs` accepts logical positions and stable pointer IDs. One contact inks, a second finger pans and zooms, and a recognized stylus takes priority. Map an inverted pen to `Tool::Eraser`. Use the initial contact in logical display units for `Camera::erase`. Record only the resulting stroke ID. The desktop mouse uses the same hit test. Reset on cancellation. Only an explicit host action may send. Keep needs a separate action after review.
- `document.rs` freezes either bounded ink or geometry clipped to a region. It can render RGBA pixels and a PNG offscreen. `selection.rs` captures only the target, circle and note. The snapshot carries scope and revision. No filesystem path, desktop handle or transcript is part of the drawing.
- `proposal.rs` accepts one typed action against the read revision and target. The host validates again before Keep. A diagram share is read-only. A line share can request a preview. Neither grants permission to edit code.
- `src/share.rs` and `src/mcp.rs` implement local discovery and stdio on Linux. The opaque share ID expires. The host owns the lifetime and permissions. Use [the connection guide](CONNECT.md) for coding clients.

[Iced lists desktop and web support](https://github.com/iced-rs/iced#features). The Linux shell also depends on Unix file permissions, a shell launcher and a child Erlang VM. Mobile hosts can wrap `inkmosphere_mobile::Surface` directly. Pass logical coordinates, stable contact IDs and monotonic times. Render committed paths and in-progress ink through its camera. Hand an explicitly requested snapshot to the native share sheet. See `android/README.md` in the checkout.

The earlier native Android adapter sends a picture. Only the portable Android package has the paired OpenCode path.
