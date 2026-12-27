# Before sharing a build

Keep accepted work on `main`. Branch from the current `main` for each change,
merge it back after review, and tag the tested commit on `main`. A release
tag identifies that commit permanently. Leave existing tags in place.

## Build the native Linux package alone

Use the [native toolchain](../NATIVE.md#build-from-source) on Linux x64.
Build on the oldest glibc you intend to support. Start from
a clean commit and a new folder.

```sh
python3 -IB scripts/release.py desktop ../linux-build
(cd ../linux-build && sha256sum --check SHA256SUMS)
```

Extract the ZIP. Verify `./inkmosphere --check` and `./inkmosphere --version`.
The script has already run `install --dry-run` on the package. Exercise a
clean profile and an upgrade. Confirm the
version, blank canvas, Shift+H, named paper, pen, voice and chat behavior
from the actual package. Do not move a tag to a candidate build.

## Prepare a version

Use one GitHub Release per version, with one asset for each supported platform
and architecture. The upstream bundle is built on Linux x64, with Python 3.12,
Git, Node 26, the [desktop and Android tools](../portable/VERIFY.md), the native Linux tools above and esbuild
0.25.12 for voice and Xcode resources. No Apple compiler is needed to prepare the
Xcode project. Describe that project as source until an Apple build passes.
Preparation runs both [practice projects](../proofs/opencode/CONVERSATIONS.md).
Each starter must pass its visible tests, fail on the intended hidden case
and pass the full check with the reference fix.

1. Use a plain `MAJOR.MINOR.PATCH` version. For example, `0.2.0` has the
   annotated tag `v0.2.0`. Use a patch increment for compatible fixes and
   a minor increment for new functionality. Increase the build number in
   [version.json](../portable/host/version.json). Match the numeric version and
   build number in the [iOS property list](../portable/ios/Info.plist).
   Match the version in the [native](../paper/app/main.blood) and
   [portable](../paper/host/main.blood) entry points.
2. Add the version and tested limitations to [CHANGELOG.md](../CHANGELOG.md).
   Land the changes on `main`. Build from a clean checkout of that commit.
3. Choose a new output path outside the checkout. Leave space for cross-build
   caches, the speech models, a disposable Android test key and all eleven archives.

```sh
out="$(mktemp -d)/candidate"
python3 -B scripts/release.py prepare "$out"
python3 -B scripts/release.py verify "$out"
(cd "$out/assets" && sha256sum --check SHA256SUMS)
```

For a single offline delivery, run `python3 -B scripts/release.py pack "$out"`.
It reads the verified assets and the matching source ZIP. It writes the
all-platforms `.tar.xz` beside the assets and prints its SHA-256. This
optional archive is separate from the 14 GitHub attachments. Verify the
archive from an empty folder and check the [offline instructions](OFFLINE.md).
Run `python3 -IB scripts/test_offline.py` for a local packaging test with
tamper cases. Share the digest separately through a trusted channel.

The builder archives the exact commit, builds from that tree and verifies
the platform headers, launch paths, version metadata, licenses, model and
mobile files. The prepared directory contains the release text in `NOTES.md`
and an `assets` folder. The source ZIP, platform ZIPs, `release.json` manifest
and `SHA256SUMS` are the only intended attachments. Development keys stay
outside those files. The disposable Android build uses a fresh test key.
For an installable upgrade, arrange secure, stable signing separately first.

## Review the result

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
4. Build only the intended packages. The release step verifies browser
   archives before assigning the additional Linux browser build the label
   `Linux-x64-Portable`. The ordinary `Linux-x64` ZIP is native. Audit the
   MIT license, notices, speech assets and runtime. Exclude development
   certificates.
5. Extract into a fresh directory. Open a blank paper without an agent login.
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
specified revision, including tracked hidden files unless marked
`export-ignore`. The checkout's `.claude` directory stays local. The
[verification workflow](../proofs/WORKFLOW.md) ships with the source.

## Stage a GitHub draft when authorized

Use the [GitHub CLI](https://cli.github.com/manual/gh_release_create) from
the intended repository. Confirm the remote repository, its visibility and
the target commit first. The target must already be on GitHub. Check that
the version has no existing release or tag. A tag that already exists can
cause GitHub to ignore the requested target.

```sh
repo="$(gh repo view --json nameWithOwner --jq .nameWithOwner)"
rev="$(git rev-parse HEAD)"
tag="$(python3 -c 'import json; print("v" + json.load(open("portable/host/version.json"))["version"])')"
gh repo view "$repo" --json nameWithOwner,visibility
gh api "repos/$repo/commits/$rev" --jq .sha
gh release list --repo "$repo"
gh api "repos/$repo/git/matching-refs/tags/$tag" --jq '.[].ref'
```

After that review, compare `rev` and `tag` with the manifest. Confirm that
`origin` points to the same repository and the commit is on `main`.
Stop if either check fails.

```sh
git fetch origin main
git merge-base --is-ancestor "$rev" origin/main
```

Create one annotated tag for the milestone. Push just that tag and verify
that the remote tag resolves to the tested commit. Stop on any discrepancy.

```sh
git remote get-url --push origin
git tag -a "$tag" "$rev" -m "Inkmosphere $tag"
git -c push.followTags=false push origin "refs/tags/$tag:refs/tags/$tag"
git ls-remote --tags origin "refs/tags/$tag^{}"
```

When authorized to stage a GitHub Release, create a **draft** from that tag.
Keep the source and the platform packages on the same release.

```sh
gh release create "$tag" "$out"/assets/* --repo "$repo" --target "$rev" --verify-tag \
  --draft --title "Inkmosphere $tag" --notes-file "$out/NOTES.md"
gh release view "$tag" --repo "$repo" --json tagName,targetCommitish,isDraft,isPrerelease,assets
```

Verify the asset names, sizes and SHA-256 digests against the local manifest.
Download and check the packages if the API omits digests. If an upload stops,
inspect the draft before resuming. Keep published files immutable and cut a new
version for fixes. Publication, signing, source visibility and release
announcements each need their own review.

Only after authorization and verification, publish the reviewed release
within the repository's existing visibility. For the current version, mark
it as latest so the [site](../site/README.md) and its install prompt follow
it without a rebuild. Check the download list and confirm the latest tag.

```sh
gh release edit "$tag" --repo "$repo" --draft=false --latest
gh release view "$tag" --repo "$repo" --json url,tagName,targetCommitish,isDraft,isPrerelease,assets
test "$(gh release view --repo "$repo" --json tagName --jq .tagName)" = "$tag"
```
