# One drawing across five platforms

Linux runs the full app. Android has a native Activity exercised in a JVM simulation. All four non-Linux targets also compile the portable touch and storage library. A library build alone leaves the app, device and conversation untested.

| Target | Evidence in this alpha | What remains |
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

The optional Linux OpenCode plugin adds a command to a local client. It runs the same packaged `inkmosphere mcp` process as Codex. The document, renderer and gesture logic know nothing about chat IDs. OpenCode 2.5.1 discovery and image transport were exercised on Linux with scripted responses. Interpretation in an authorized OpenCode chat still needs a live check.

- `core/src/paper.rs` validates events, replays history and rejects stale or conflicting edits. Store signed world points. The in-process mobile journal writes the same checksummed events. Its tests cover torn appends, retry after a lost acknowledgement and Undo. The Linux runtime retains its supervised writer.
- `interaction.rs` converts between screen and sheet coordinates. The host maps gestures to intents. `contact.rs` accepts logical positions and stable pointer IDs. One contact inks, a second finger pans and zooms, and a recognized stylus takes priority. Map an inverted pen to `Tool::Eraser`. Use the initial contact in logical display units for `Camera::erase`. Record only the resulting stroke ID. The desktop mouse uses the same hit test. Reset on cancellation. Only an explicit host action may send. Keep needs a separate action after review.
- `document.rs` freezes either bounded ink or geometry clipped to a region. It can render RGBA pixels and a PNG offscreen. `selection.rs` captures only the target, circle and note. The snapshot carries scope and revision. No filesystem path, desktop handle or transcript is part of the drawing.
- `proposal.rs` accepts one typed action against the read revision and target. The host validates again before Keep. A diagram share is read-only. A line share can request a preview. Neither grants permission to edit code.
- `src/share.rs` and `src/mcp.rs` implement local discovery and stdio on Linux. The opaque share ID expires. The host owns the lifetime and permissions. Use [the connection guide](CONNECT.md) for coding clients.

[Iced lists desktop and web support](https://github.com/iced-rs/iced#features). The Linux shell also depends on Unix file permissions, a shell launcher and a child Erlang VM. Mobile hosts can wrap `inkmosphere_mobile::Surface` directly. Pass logical coordinates, stable contact IDs and monotonic times. Render committed paths and in-progress ink through its camera. Hand an explicitly requested snapshot to the native share sheet. See `android/README.md` in the checkout.

Android currently sends a picture. A receiving client owns the conversation and any action approvals. Cross-device reviewable edits still need a private transfer and return path with the same revision checks. A local temporary share ID alone cannot bridge devices.
