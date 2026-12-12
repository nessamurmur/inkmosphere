# Changes

## 0.2.0-alpha.1

The first packaged preview brings sketching, a spoken request and a coding
conversation together. Start with the editable **Client → API → Worker**
example. Let the invoice retry while a receipt gets through.

- Draw on a sheet with no toolbar. Pan and zoom, erase a stroke, undo and
  redo. Press Space on desktop to play hand-drawn arrows.
- Choose the whole sheet or a region. Hold V on desktop for local English
  dictation. Check the caption before sharing.
- Copy a picture for your existing chat or use the optional desktop MCP
  tools. A proposed motion on a circled line stays in preview until Keep.
- Explore the Python worker and its tests, generated properties and models.
  The source includes the community guides and offline website builder.

### Choosing a download

Extract the entire ZIP. Keep its `speech` folder with the launcher. The
desktop builds require a recent Chromium browser. Use `--version` to check
the installed build and `--sample` to open the example. The app works
locally without an agent account.

| Download suffix | What to expect |
| --- | --- |
| `Linux-x64.zip` | Best-tested path. Run `./inkmosphere --sample` in the extracted folder. |
| `Linux-ARM64.zip`, `Linux-ARMv7.zip`, `Linux-x86.zip` | Linux builds. Additional architectures tested under emulation. |
| `Windows-x64.zip`, `Windows-ARM64.zip`, `Windows-x86.zip` | Cross-built, unsigned. Run `.\inkmosphere.exe --sample` in PowerShell. Native runs remain open. |
| `macOS-ARM64.zip` | Apple silicon bundle, cross-built. Native execution, signing and notarization remain open. |
| `Android.zip` | Development-signed test APK for Android 11+. Review the signing warning below. |
| `iOS-Xcode.zip` | iOS 17+ project for Xcode. Requires an Apple build. No installable IPA is included. |
| `source.zip` | Exact source, MIT license, contributor guide, tests and site builder. |

The **x86** suffix means 32-bit. A compatible local browser is a separate
requirement. Physical microphones, pens, screen readers and mobile sharing
still need device testing. Use normal operating-system protections.

### Before upgrading

Keep a backup of your drawings. This alpha has no automatic migration from
the older native Linux journal. Android test packages use development signing
keys. A differently signed build cannot update an existing installation in
place. Uninstalling clears local drawings. Use a disposable test device or
profile and retain your original installation if it contains work you need.

A clipboard or chat can retain earlier copies. Review each image and
destination. Your client controls project permissions, model access and
provider charges. See `START-HERE.md`, `PROJECT.md` and the source's
`PLATFORMS.md` for the limits of the available builds.
