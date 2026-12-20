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
[[ -x $dir/quint_evaluator ]] && exit 0
[[ $archive == .tar.gz ]] || { echo "Unsupported evaluator archive: $archive" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
curl -fsSL --retry 3 -o "$work/evaluator.tar.gz" \
    "https://github.com/quint-co/quint/releases/download/evaluator/$version/quint_evaluator-$triple$archive"
mkdir -p "$work/unpacked" "$(dirname "$dir")"
tar -xzf "$work/evaluator.tar.gz" -C "$work/unpacked"
chmod +x "$work/unpacked/quint_evaluator"
mv -T "$work/unpacked" "$dir" 2>/dev/null || [[ -x $dir/quint_evaluator ]]
echo "Installed Quint evaluator $version in $dir"
