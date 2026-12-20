# Contributing to Inkmosphere

Pick a moment on the paper that could feel better. A short description of what you
tried and what happened is useful even without a patch. We welcome documentation,
accessibility reports, small test cases, fixes and new experiments.

## Start with a small, offline change

1. Branch from the current `main` in your fork or local copy. Start at the project root.
2. Run `python3 -B scripts/check.py` with Python 3.12. It checks local guide
   links and runs the example worker's unit tests and state exploration.
   No account, microphone or paid API is involved.
3. Follow the smallest path below that can reproduce the problem. For behavior
   changes, add a failing example before the fix. Keep the change focused and
   leave unrelated formatting alone.
4. Run the same check again and exercise the actual entry point. For a packaging
   fix, extract into a new directory and use a temporary home and XDG directories.
5. Review `git diff --check`, `git status --short` and the complete diff. Include
   the user-visible result, reproduction steps, commands, failures and remaining
   limits when you send the patch or open a pull request.

## Where changes land

Target `main` with your pull request. Keep accepted changes on `main` and
[tag releases](docs/RELEASE.md) there as `vMAJOR.MINOR.PATCH`. The
`gh-pages` branch holds the published site.

## Ready to merge

A pull request is ready to merge when all of these are true:

- CI is green, including the Quint history, Quint journal, and Quint front-end
  workflows plus any other checks on the pull request.
- `python3 -B scripts/check.py` passes to verify local guide links and the
  example project.
- `bash quint/check.sh` passes when the change touches verified behavior or
  models. `bash proofs/check-revision.sh` passes when the change touches the
  Gleam sheet or its Lynx laws. These apply only when those parts change and
  are not needed for docs-only changes.
- The diff, commits, and pull request text pass a public-safety check with no
  secrets, local paths, private URLs, or personal data.
- Review findings are fixed or answered with a reason.
- User-visible changes update the relevant docs and add an entry under
  `Unreleased` in [CHANGELOG.md](CHANGELOG.md).
- The branch is up to date with `main`.

## Find the right part

| I want to work on… | Start here | A focused check |
| --- | --- | --- |
| The example project | [worker](examples/worker/README.md) | `python3 -B scripts/check.py` |
| Arrow motion or input | [motion](portable/web/motion.js) and [gestures](portable/web/input.js) | `node --test portable/tests/*.test.mjs` with Node 24+ |
| Cropping, revisions, Undo | [shared core](core/src/lib.rs) and [Wasm adapter](portable/engine/src/lib.rs) | `cargo test --locked -p inkmosphere-core -p inkmosphere-web` |
| Linux x64, pen input or local chat tools | [Rust window](src/ui.rs), [MCP](src/mcp.rs) and [Linux guide](NATIVE.md) | `ICED_TEST_BACKEND=tiny-skia cargo test --locked -p digital-paper` and an extracted package |
| Portable browser launcher or MCP | [host](portable/host) and [connection guide](portable/PROJECT.md) | `bash portable/build.sh linux/amd64` then `(cd portable/host && go test -race ./...)` on Linux |
| Conversation binding | [OpenCode adapter](scripts/opencode/index.js) | `node --test tests/opencode.test.mjs` |
| Native Linux and Gleam | [native guide](NATIVE.md) | `(cd sheet && gleam format --check src test && gleam test)` |
| Device inputs | [Android](portable/android/README.md) or [iOS](portable/ios/README.md) | Follow the platform checklist. Record the device and input source. |
| The website | [site guide](site/README.md) | `python3 -B site/build.py` and open the generated page |

The [build guide](portable/VERIFY.md) lists exact tools, heavier tests, crash recovery
and speech fixtures. For complex decisions, describe the invariant and how a test
can break it. The [verification guide](proofs/README.md) explains how Lynx checks
compiled Gleam decisions, Hegel compares implementations with models, and Bombadil
exercises the packaged browser app. Run the relevant subset and give a reproducible
seed or minimized trace when a generated test finds a failure.

Follow the [Quint setup](quint/README.md), then run `bash quint/check.sh` to check
undo and redo history, tablet input, journal recovery, and all front-end models
(Review, Ink, Mark, Voice, Answer, Binding, Crop, and Motion). When editing
verified code, follow the
[formal-verification skill](.claude/skills/formal-verify-inkmosphere/SKILL.md)
to see which Quint models or Lynx laws cover the change, read counterexamples,
and keep the models, laws, and coverage record in step with the code.

## What to preserve

- The app opens onto paper. Keep setup, prompts and persistent controls off it.
  Give gestures a keyboard or accessibility path where possible.
- Drawing, pausing, playback, speaking and transcription cannot submit. An explicit
  region bounds everything the agent can read. An empty region shares nothing.
- A new share requires a deliberate action. Keep the selected scope on retry.
  Never guess a destination or silently send to a second conversation.
- Separate previews, Keep, Undo and approval for project changes. Reject stale
  proposals. Exercise cancellation, restart and repeated requests.
- Keep device bindings at the edge and the document format portable. Describe
  compatibility and recovery before changing stored data.

## Safe reports and patches

Use synthetic ink and a disposable project. Exclude real conversations, recordings,
paper journals, private URLs, clipboard requests, local sign-in data and signing
keys. [Privacy](PRIVACY.md) explains why. Send possible vulnerabilities through the
[private reporting path](SECURITY.md). Follow the [community guidelines](CODE_OF_CONDUCT.md).

Describe simulations, real clients with scripted replies, live model turns and
physical devices separately. A real provider is optional. Keep ordinary tests
offline once their dependencies are installed. Please include only work you are
entitled to contribute under the [MIT License](LICENSE), and document the source
and license of any third-party material.
