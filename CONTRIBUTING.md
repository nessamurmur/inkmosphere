# Contributing to Inkmosphere

Pick a moment on the paper that could feel better. A short description of what you
tried and what happened is useful even without a patch. We welcome documentation,
accessibility reports, small test cases, fixes and new experiments.

## Start with a small, offline change

1. Branch from the current `main` in your fork or local copy. Start at the project root.
2. Run `python3 -B scripts/check.py` with Python 3.12. It checks local guide
   links, runs the example worker's unit tests and state exploration, and
   tests the build scripts. With Blood installed it also checks real compiler
   output, which takes about 20 seconds.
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

- The Blood and Quint CI jobs and any other checks on the pull request pass.
- Run `python3 -B scripts/check.py` to check the guides and example project.
- For verified behavior, start with the [models](paper/models/README.md)
  and `bash proofs/verify.sh --blood`. Run `bash quint/check.sh` for shared
  rules and the relevant end-to-end tests before merging.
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
| Pen, touch, playback or dictation | [browser](paper/browser) and [input](paper/ink/surface.blood) | `blood test --engine native paper/browser` |
| Cropping, revisions, Undo | [paper](paper/ink) and [Wasm](paper/web) | `blood test --engine native paper/ink` |
| Storage and recovery | [journal](paper/store) | `blood test --engine native paper/store` |
| Linux desktop and MCP | [app](paper/app) and [native guide](NATIVE.md) | Build with `bash scripts/build.sh`, then run `python3 -B tests/blood/session.py target/blood/inkmosphere` |
| Portable launcher and tools | [host](paper/host), [session](paper/portal) and [connection guide](portable/PROJECT.md) | `blood test --engine native paper/portal` then `bash portable/build.sh linux/amd64` |
| Conversation binding | [client](paper/client) and [OpenCode adapter](scripts/opencode/index.js) | `blood test --engine native paper/client` then `bash proofs/verify.sh --logic` |
| Installation | [setup](paper/setup) | `python3 -IB scripts/test_install.py` |
| Build scripts | [downloads](portable/dependency.py) and [32-bit rewrites](portable/abi32/README.md) | `python3 -IB scripts/test_build.py` |
| Device inputs | [Native Android](android/README.md), [Android WebView](portable/android/README.md) or [iOS](portable/ios/README.md) | Follow the platform checklist. Record the device and input source. |
| Practice paper | [desk](paper/practice) and [site](site/README.md) | `blood test --engine native paper/practice` and `python3 -B site/test_build.py` |

Use Blood 0.0.20 and run `blood pkg fetch` before the first check. The
[verification guide](proofs/README.md) explains the full run, fault injection,
device tests and the comparison against the prior release. See also the
[portable build guide](portable/VERIFY.md) and [Quint commands](quint/README.md).

When editing verified code, follow the
[formal verification workflow](proofs/WORKFLOW.md).
Start by describing an observable failure. Extend the model and demonstrate
a counterexample on a broken implementation. Keep a regression test with a
reproducible seed or minimal trace.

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
