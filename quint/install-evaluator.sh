#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
read -r version triple archive dir < <(node -e '
const q = "./node_modules/@informalsystems/quint/dist/src/";
const { QUINT_EVALUATOR_VERSION: v } = require(q + "rust/binaryManager.js");
const t = require(q + "download.js").releaseTarget(process.platform, process.arch);
if (t.isLeft()) { console.error(t.value); process.exit(1); }
console.log(v, t.value.triple, t.value.archive, require(q + "config.js").rustEvaluatorDir(v));
')
[[ $archive == .tar.gz ]] || exit 0
[[ -x $dir/quint_evaluator ]] && exit 0
mkdir -p "$dir"
work=$(mktemp -d "$dir/.install.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
curl -fsSL --retry 3 -o "$work/evaluator.tar.gz" \
    "https://github.com/quint-co/quint/releases/download/evaluator/$version/quint_evaluator-$triple$archive"
tar -xzf "$work/evaluator.tar.gz" -C "$work"
chmod +x "$work/quint_evaluator"
mv -f "$work/quint_evaluator" "$dir/quint_evaluator"
echo "Installed Quint evaluator $version in $dir"
