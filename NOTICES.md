# Project and third-party notices

The [MIT License](LICENSE) applies to Inkmosphere and its documentation.
Third-party code, typefaces, speech models and tools retain their own terms.

- **Native Linux x64** includes the project license, `THIRD-PARTY.txt` for
  the [locked Rust and Gleam packages](scripts/native_notices.py), Iced’s
  Fira Sans and the Erlang runtime. The build includes the Rust standard
  library notices when supplied by the toolchain. `speech/NOTICE.txt` covers
  [Vosk](https://alphacephei.com/vosk/), its small US English model and
  OpenBLAS. [Speech preparation](scripts/package-speech.py) verifies downloads.
- **Portable packages** contain `LICENSE` and `THIRD-PARTY.txt`. The
  [notice generator](portable/notices.py) collects texts for the shipped Rust
  dependency tree, Go runtime, UUID, Vosk browser code and local speech assets.
  Desktop and Android readback uses the English int4 model and Grace voice from
  [KittenTTS 2 Nano](https://huggingface.co/KittenML/kitten-tts-2-nano),
  its [CMUdict](https://github.com/cmusphinx/cmudict)-derived pronunciations
  and [ONNX Runtime Web](https://github.com/microsoft/onnxruntime/tree/v1.31.1/js/web).
  The [asset builder](portable/assets.py) verifies the upstream downloads.
  Keep both files with a distribution.
- **Website** uses unmodified Latin WOFF2 files from Fontsource under the
  SIL Open Font License 1.1. The notices accompany
  [Fraunces](site/assets/fraunces-LICENSE.txt),
  [DM Sans](site/assets/dm-sans-LICENSE.txt) and
  [Caveat](site/assets/caveat-LICENSE.txt). The illustration was created
  for Inkmosphere using image generation. The website builder can include
  an optional independently supplied film. Confirm rights for that film,
  its voices and any music before distribution.
- **Other builds** have different dependencies. When distributing the
  native Linux runtime, platform-specific binaries or changed packages,
  check the actual linked and bundled components. The portable notice
  generator does not inventory every possible build. Include any additional
  notices or source offers those components require.

See the [release checklist](docs/RELEASE.md) for a clean packaging check.
