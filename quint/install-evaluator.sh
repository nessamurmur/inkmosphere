#!/usr/bin/env bash
# Install the Rust evaluator that the pinned quint expects, once, before any
# quint command runs. Without it, every parallel "quint test" process asks the
# GitHub API for the release, which can hit its rate limit (QNT516) and race
# on the same download. The release asset URL below is not an API call.
set -euo pipefail
cd "$(dirname "$0")"
read -r version triple archive dir < <(node -e '
const q = "./node_modules/@informalsystems/quint/dist/src/";
const { QUINT_EVALUATOR_VERSION: v } = require(q + "rust/binaryManager.js");
const t = require(q + "download.js").releaseTarget(process.platform, process.arch);
if (t.isLeft()) { console.error(t.value); process.exit(1); }
console.log(v, t.value.triple, t.value.archive, require(q + "config.js").rustEvaluatorDir(v));
')
# Windows releases are ZIP files with an .exe; quint still fetches those itself.
[[ $archive == .tar.gz ]] || exit 0
[[ -x $dir/quint_evaluator ]] && exit 0
mkdir -p "$dir"
work=$(mktemp -d "$dir/.install.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
curl -fsSL --retry 3 -o "$work/evaluator.tar.gz" \
    "https://github.com/quint-co/quint/releases/download/evaluator/$version/quint_evaluator-$triple$archive"
tar -xzf "$work/evaluator.tar.gz" -C "$work"
chmod +x "$work/quint_evaluator"
# A rename within the same directory is atomic, so a concurrent run never sees a partial file.
mv -f "$work/quint_evaluator" "$dir/quint_evaluator"
echo "Installed Quint evaluator $version in $dir"
