#!/usr/bin/env bash
# Change the renderer and gesture recognizer in a disposable copy.
set -euo pipefail
cd "$(dirname "$0")/../.."
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work"/{portable/web,portable/tests,proofs/hegel}
cp portable/web/{motion,input,review}.js "$work/portable/web/"
cp portable/tests/surface.mjs "$work/portable/tests/"
cp proofs/hegel/{driver,quint,motion.test,mark.test}.mjs "$work/proofs/hegel/"
ln -s "$PWD/proofs/hegel/node_modules" "$work/proofs/hegel/"
ln -s "$PWD/quint" "$work/quint"
cd "$work"

# Point a wing ahead of the tip in the renderer, leaving the model intact.
sed -i 's/tip\[0\]-dx\*l/tip[0]+dx*l/' portable/web/motion.js
if node --test --test-reporter=tap proofs/hegel/motion.test.mjs >motion.log 2>&1 ||
   ! grep -q 'Motion disagrees with Quint' motion.log; then
  tail -20 motion.log >&2
  exit 1
fi
echo 'Hegel caught reversed arrow geometry against executable Quint'
sed -i 's/x>=152/x>=110/' portable/web/review.js
if node --test --test-reporter=tap proofs/hegel/mark.test.mjs >mark.log 2>&1 ||
   ! grep -q 'Mark disagrees with Quint' mark.log; then
  tail -20 mark.log >&2
  exit 1
fi
echo 'Hegel caught a shortened gesture accepting a proposal'
