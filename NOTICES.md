# Project and third-party notices

The [MIT License](LICENSE) applies to Inkmosphere and its documentation.
Third-party code, typefaces, speech models and tools retain their own terms.

- **Portable packages** contain `LICENSE` and `THIRD-PARTY.txt`. The
  [notice generator](portable/notices.py) collects texts for the shipped Rust
  dependency tree, Go runtime, UUID, Vosk browser code and local speech assets.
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
