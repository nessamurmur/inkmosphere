# Project and third-party notices

The [MIT License](LICENSE) applies to Inkmosphere and its documentation.
Third-party code, typefaces, speech models and tools retain their own terms.
The Blood renderer follows [tiny-skia](notices/tiny-skia.txt) conventions
for one-pixel lines. Keep that notice with the drawing engine.

- **Native Linux x64** includes the project license and the [Blood runtime
  and package notice](notices/Blood.txt) in `THIRD-PARTY.txt`. The desktop
  uses the system's GTK 3, GDK, GIO, GLib, Pango and Cairo libraries.
  `speech/NOTICE.txt` covers
  [Vosk](https://alphacephei.com/vosk/), its small US English model and
  OpenBLAS. [Speech preparation](scripts/package-speech.py) verifies downloads.
- **Portable packages** contain `LICENSE` and `THIRD-PARTY.txt`. The
  [notice generator](portable/notices.py) includes the [Blood](notices/Blood.txt)
  and [Zig](notices/Zig.txt) runtimes, [mingw-w64](notices/mingw-w64.txt),
  UUID, Vosk browser code and local speech assets.
  Desktop and Android readback uses the English int4 model and Grace voice from
  [KittenTTS 2 Nano](https://huggingface.co/KittenML/kitten-tts-2-nano),
  its [CMUdict](https://github.com/cmusphinx/cmudict)-derived pronunciations
  and [ONNX Runtime Web](https://github.com/microsoft/onnxruntime/tree/v1.31.1/js/web).
  The [asset builder](portable/assets.py) verifies the upstream downloads.
  Keep both files with a distribution.
- **Native Android** includes the project license, Blood and tiny-skia
  notices in the APK assets.
- **Website** includes the Blood notice with its local practice module.
  It uses unmodified Latin WOFF2 files from Fontsource under the
  SIL Open Font License 1.1. The notices accompany
  [Inter](site/assets/inter-LICENSE.txt),
  [Inter Tight](site/assets/inter-tight-LICENSE.txt) and
  [IBM Plex Mono](site/assets/ibm-plex-mono-LICENSE.txt).
  The hero illustration pairs the Inkmosphere planet with the butterfly
  writer from [Nessa Jane’s Garden](https://blog.nessajane.tech/brand-kit/).
  It was generated for this site using those references. See the
  [film notes](site/README.md) for the demo and voice credits.
- **Other builds** have different dependencies. When distributing the
  native Linux runtime, platform-specific binaries or changed packages,
  check the actual linked and bundled components. The portable notice
  generator does not inventory every possible build. Include any additional
  notices or source offers those components require.

See the [release checklist](docs/RELEASE.md) for a clean packaging check.
