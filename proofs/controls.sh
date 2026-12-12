#!/usr/bin/env bash
# Wrong implementations must actually trip a gate. Only mutate disposable copies.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work"/{proofs/hegel,sheet/build,portable/host/assets}
cp proofs/{*.erl,*.dfy,check-revision.sh} "$work/proofs/"
cp proofs/hegel/host.{mod,sum} "$work/proofs/hegel/"
cp -R sheet/src sheet/test sheet/{gleam,manifest}.toml "$work/sheet/"
if [[ -d sheet/build/packages ]]; then cp -R sheet/build/packages "$work/sheet/build/"; fi
cp portable/host/{*.go,go.mod} "$work/portable/host/"
cp portable/web/index.html "$work/portable/host/assets/"
cd "$work"

sed -i 's/Retry(old.base + 1)/Retry(old.base + 2)/' sheet/src/paper.gleam
if bash proofs/check-revision.sh >lynx.log 2>&1 ||
   ! grep -q 'declaration: "retry_same/9"' lynx.log || ! grep -q 'unsolved goals' lynx.log; then
  tail -30 lynx.log >&2
  exit 1
fi
echo 'Lynx caught wrong retry revision'

sed -i 's/s.phase.Decoding? && s.ticket == job/s.phase.Decoding?/' proofs/Voice.dfy
if dafny verify proofs/Voice.dfy >dafny.log 2>&1 ||
   ! grep -q 'postcondition could not be proved' dafny.log; then
  tail -20 dafny.log >&2
  exit 1
fi
echo 'Dafny caught stale transcript acceptance'

sed -i 's/!r.success && r.attempt == b.attempt/!r.success/' proofs/Binding.dfy
if dafny verify proofs/Binding.dfy >binding.log 2>&1 ||
   ! grep -q 'postcondition could not be proved' binding.log ||
   ! grep -q 'Replies(b,replies).active' binding.log; then
  tail -20 binding.log >&2
  exit 1
fi
echo 'Dafny caught an older failure revoking a newer retry'

# The original bug: acknowledge an existing event ID at a fresh base.
cd portable/host
sed -i '/^\s*if j.seen\[item.ID\] {$/,+2d' journal.go
if go test -count=1 -tags hegel -modfile=../../proofs/hegel/host.mod \
    -run '^TestHegelRecoverOneHistory$' . >go.log 2>&1 ||
   ! grep -q 'accepted conflicting event id=' go.log; then
  tail -18 go.log >&2
  exit 1
fi
echo 'Hegel caught rebased edit ID'
