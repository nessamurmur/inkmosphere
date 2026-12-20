#!/usr/bin/env bash
# Wrong implementations must actually trip a gate. Only mutate disposable copies.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work"/{proofs/hegel,sheet/build,portable/host/assets}
cp proofs/{*.erl,check-revision.sh} "$work/proofs/"
cp proofs/hegel/host.{mod,sum} "$work/proofs/hegel/"
cp -R sheet/src sheet/test sheet/{gleam,manifest}.toml "$work/sheet/"
if [[ -d sheet/build/packages ]]; then cp -R sheet/build/packages "$work/sheet/build/"; fi
cp portable/host/{*.go,go.mod,version.json,bundle.json} "$work/portable/host/"
cp portable/web/index.html "$work/portable/host/assets/"
bash proofs/hegel/controls.sh
cd "$work"

sed -i 's/Retry(old.base + 1)/Retry(old.base + 2)/' sheet/src/paper.gleam
if bash proofs/check-revision.sh >lynx.log 2>&1 ||
   ! grep -q 'declaration: "retry_same/9"' lynx.log || ! grep -q 'unsolved goals' lynx.log; then
  tail -30 lynx.log >&2
  exit 1
fi
echo 'Lynx caught wrong retry revision'

# The original bug: acknowledge an existing event ID at a fresh base.
cd portable/host
sed -i 's/if kind == "claim" {/if kind == "claim" || kind == "unknown" {/' conversation.go
if go test -count=1 -tags hegel -modfile=../../proofs/hegel/host.mod \
    -run '^TestHegelOnePrivateClaim$' . >claim.log 2>&1 ||
   ! grep -q 'receipt violated dispatch model' claim.log; then
  tail -18 claim.log >&2
  exit 1
fi
echo 'Hegel caught disclosure on an unrecognized receipt'
sed -i '/^\s*if j.seen\[item.ID\] {$/,+2d' journal.go
if go test -count=1 -tags hegel -modfile=../../proofs/hegel/host.mod \
    -run '^TestHegelRecoverOneHistory$' . >go.log 2>&1 ||
   ! grep -q 'accepted conflicting event id=' go.log; then
  tail -18 go.log >&2
  exit 1
fi
echo 'Hegel caught rebased edit ID'
sed -i 's/if !bytes.Equal(current, projectPlugin(id)) {/if false \&\& !bytes.Equal(current, projectPlugin(id)) {/' link.go
if go test -count=1 -tags hegel -modfile=../../proofs/hegel/host.mod \
    -run '^TestHegelInstallOwnership$' . >link.log 2>&1 ||
   ! grep -q 'wrong result for {foreign' link.log; then
  tail -18 link.log >&2
  exit 1
fi
echo 'Hegel caught a foreign plugin being treated as owned'
sed -i 's/a.delivery == "queued"/a.delivery != "unavailable"/' answer.go
if go test -count=1 -tags hegel -modfile=../../proofs/hegel/host.mod \
    -run '^TestHegelReplyNeverLeavesTheWrongSheet$' . >reply.log 2>&1 ||
   ! grep -q 'violated the reply model' reply.log; then
  tail -18 reply.log >&2
  exit 1
fi
echo 'Hegel caught an answer released before confirmation'
