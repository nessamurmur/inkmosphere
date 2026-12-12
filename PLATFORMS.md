# One drawing across five platforms

The Linux package runs the whole app. The other four targets have a compiled Rust library. A library build checks the drawing code for a target. It does not link an app, exercise a device, or test an agent on that system.

| Target | Evidence in this alpha | What remains |
| --- | --- | --- |
| Linux x86-64 | Packaged app run on X11 with simulated mouse and keyboard. Active Codex conversation used the stdio MCP tools. Touch events simulated in tests. | Physical pen, touch hardware, Wayland and a signed-in standalone Codex CLI. |
| macOS arm64 | Shared library built | Exercise the desktop window, Command shortcuts and pasteboard. Adapt the data directory, package the sheet runtime and test signing and permissions. |
| Windows x86-64 | Shared library built | Use a per-user directory with private access, native startup and locking, and a Windows sheet runtime. Test path quoting, clipboard and pointer input. |
| Android arm64 | Shared library built. Synthetic Android 14 MotionEvents replayed on Linux through the shared code. | Map MotionEvent samples to contacts, draw into a native surface and use app-private persistence and explicit sharing. Verify with a pen and fingers on a device. |
| iOS arm64 | Shared library built | Map UIKit or Pencil input to contacts, render in a native view and use app-private persistence and explicit sharing. Verify on a device. |

## Rebuild the shared code

The [Rust target list](https://doc.rust-lang.org/rustc/platform-support.html) describes the standard libraries. With the listed targets installed for the same Rust version, run from the checkout

```sh
cargo test --locked -p inkmosphere-core
for target in aarch64-apple-darwin x86_64-pc-windows-msvc aarch64-linux-android aarch64-apple-ios
do
  cargo build --locked -p inkmosphere-core --lib --target "$target"
done
```

This builds an rlib for each architecture. It skips Iced, clipboard drivers, the executable and the Gleam build script.

## Where to connect a host

- `core/src/paper.rs` validates events, replays history and rejects stale or conflicting edits. Store signed world points. Keep local storage and crash recovery in the host. An in-process journal on mobile must pass the same idempotent retry and Undo checks before it can replace the supervised runtime.
- `interaction.rs` converts between screen and sheet coordinates. The host maps gestures to intents. `contact.rs` accepts logical positions and stable pointer IDs. One contact inks, a second finger pans and zooms, and a recognized stylus takes priority. Reset on cancellation. Only an explicit host action may send. Keep needs a separate action after review.
- `document.rs` freezes either bounded ink or geometry clipped to a region. It can render RGBA pixels and a PNG offscreen. `selection.rs` captures only the target, circle and note. The snapshot carries scope and revision. No filesystem path, desktop handle or transcript is part of the drawing.
- `proposal.rs` accepts one typed action against the read revision and target. The host validates again before Keep. A diagram share is read-only. A line share can request a preview. Neither grants permission to edit code.
- `src/share.rs` and `src/mcp.rs` implement local discovery and stdio on Linux. The opaque share ID expires. The host owns the lifetime and permissions. Use [the connection guide](CONNECT.md) for coding clients.

[Iced lists desktop and web support](https://github.com/iced-rs/iced#features). The current shell also depends on Unix file permissions, a shell launcher and a child Erlang VM. For mobile, the smallest route is a native view and input adapter around the same Rust core, an in-process journal, and a user-invoked image attachment using the system share sheet. Cross-device reviewable edits still need a private transfer and return path with the same revision checks. A local temporary share ID alone cannot bridge devices.
