#!/usr/bin/env bash
# Mutate only a disposable Blood checkout. Execute the same DOM/canvas
# tests and independent Quint oracle used by the unmodified application.
set -euo pipefail
cd "$(dirname "$0")/../.."
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/.blood" "$work/tests/blood"
cp workspace.blood package.lock "$work"
cp -R paper "$work/"
cp -R tests/blood/{setupfixture,oracle} "$work/tests/blood/"
cp -R .blood/pkgs "$work/.blood/"
export INK_WASM="$work/paper.wasm"
mutant() {
  (cd "$work" && blood build web.root --emit cdylib --target wasm32-unknown-unknown -o paper.wasm)
  if node --test --test-reporter=tap "proofs/hegel/$1.test.mjs" >"$work/$1.log" 2>&1 ||
     ! grep -q "$2 disagrees with Quint" "$work/$1.log"; then
    tail -40 "$work/$1.log" >&2
    exit 1
  fi
}
sed -i 's/tip.x-d.x\*extent/tip.x+d.x*extent/' "$work/paper/browser/motion.blood"
mutant motion Motion
echo 'Hegel caught reversed arrow geometry against executable Quint'
cp paper/browser/motion.blood "$work/paper/browser/"
sed -i 's/x >= 152.0/x >= 110.0/' "$work/paper/browser/mark.blood"
mutant mark Mark
echo 'Hegel caught a shortened gesture accepting a proposal'
