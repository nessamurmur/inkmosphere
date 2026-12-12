# Before sharing a build

Use this checklist for your own fork or a proposed upstream release. Packaging
is local. Publishing or changing repository visibility is a separate decision.

1. Review the files **and history** for private data, author details, signing
   material and permission to redistribute each asset. A clean ZIP alone cannot
   establish that the repository history is suitable to open. Confirm the MIT
   notice and [third-party terms](../NOTICES.md).
2. Decide who receives reports, set up a usable private reporting channel and
   check the [security policy](../SECURITY.md). Confirm contribution templates,
   supported versions, community contacts and documentation for your fork.
3. Start from the intended commit in a clean directory. Run
   `python3 -B scripts/check.py`, the [app checks](../portable/VERIFY.md)
   and the [model and property checks](../proofs/README.md) for the affected
   boundaries. Record tool versions, seed, limitations and failures.
4. Build only the intended packages. Verify each new archive with
   `python3 -B portable/tests/packages.py path/to/Inkmosphere-Linux-x64.zip`
   or the corresponding target name. Confirm the MIT license, dependency
   notices, model integrity and example. Exclude development certificates.
   Independently audit the [native edition](../NATIVE.md) if distributing it.
5. Extract into a fresh directory. Run the example without an agent login.
   Check playback, voice cancellation, a crop, retry after a failed handoff,
   preview rejection, explicit Keep, reopening and Undo. Use synthetic ink.
   Label simulated input, emulation, real device use and connected model
   output separately. Update the [platform table](../PLATFORMS.md).
6. Keep an immutable record of the reviewed revision, packaging commands,
   tested platforms, checksums and any migration or backup advice. Confirm
   signing status. Do not suggest bypassing an operating system warning.
7. For the [website](../site/README.md), inspect every included attachment,
   play the final soundtrack and check its captions. Review the copy against
   the tested packages. Never substitute a guessed release URL, private
   checkout link or an unreviewed build directory for an approved download.

A source-only preview can be prepared without any hosting service.

```sh
git status --short
git archive --format=zip --prefix=Inkmosphere/ -o /tmp/Inkmosphere-source.zip HEAD
python3 -m zipfile -l /tmp/Inkmosphere-source.zip
```

Use a new, private output path on your machine. Inspect the actual archive
before attaching it anywhere. Git archives contain tracked files from the
specified revision, including tracked hidden files.
