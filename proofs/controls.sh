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
cp portable/host/{*.go,go.mod,version.json,bundle.json} "$work/portable/host/"
cp portable/web/index.html "$work/portable/host/assets/"
if [[ -n "${INK_DAFNY:-}" ]]; then
  mkdir -p "$work"/{portable/web,portable/tests,examples/worker}
  cp portable/web/{motion,input,review}.js "$work/portable/web/"
  cp portable/tests/surface.mjs "$work/portable/tests/"
  cp examples/worker/*.py "$work/examples/worker/"
  cp proofs/hegel/{driver.mjs,motion.test.mjs,mark.test.mjs,reference.py} "$work/proofs/hegel/"
  ln -s "$PWD/proofs/hegel/node_modules" "$work/proofs/hegel/node_modules"
fi
cd "$work"

sed -i 's/Retry(old.base + 1)/Retry(old.base + 2)/' sheet/src/paper.gleam
if bash proofs/check-revision.sh >lynx.log 2>&1 ||
   ! grep -q 'declaration: "retry_same/9"' lynx.log || ! grep -q 'unsolved goals' lynx.log; then
  tail -30 lynx.log >&2
  exit 1
fi
echo 'Lynx caught wrong retry revision'

cp proofs/Voice.dfy clean-voice.dfy
sed -i 's/) \&\& s.ticket == job/)/' proofs/Voice.dfy
if dafny verify proofs/Voice.dfy >dafny.log 2>&1 ||
   ! grep -q 'postcondition could not be proved' dafny.log; then
  tail -20 dafny.log >&2
  exit 1
fi
echo 'Dafny caught stale transcript acceptance'

cp clean-voice.dfy proofs/Voice.dfy
sed -i 's/s.phase.Recording? then s.(phase := Decoding)/s.phase.Recording? then s.(phase := ForChat)/' proofs/Voice.dfy
if dafny verify proofs/Voice.dfy >talk.log 2>&1 ||
   ! grep -q 'postcondition could not be proved' talk.log ||
   ! grep -q 'Listen(s,Stop).phase.ForChat?' talk.log; then
  tail -22 talk.log >&2
  exit 1
fi
echo 'Dafny caught ordinary dictation arming a chat prompt'

sed -i 's/!r.success && r.attempt == b.attempt/!r.success/' proofs/Binding.dfy
if dafny verify proofs/Binding.dfy >binding.log 2>&1 ||
   ! grep -q 'postcondition could not be proved' binding.log ||
   ! grep -q 'Replies(b,replies).active' binding.log; then
  tail -20 binding.log >&2
  exit 1
fi
echo 'Dafny caught an older failure revoking a newer retry'

sed -i 's/job == 0 || p.active != job/job == 0/' proofs/Answer.dfy
if dafny verify proofs/Answer.dfy >answer.log 2>&1 ||
   ! grep -q 'postcondition could not be proved' answer.log; then
  tail -20 answer.log >&2
  exit 1
fi
echo 'Dafny caught delayed playback after cancellation'

if [[ -n "${INK_DAFNY:-}" ]]; then
  # Point a wing ahead of the tip in the renderer, leaving the model intact.
  sed -i 's/tip\[0\]-dx\*l/tip[0]+dx*l/' portable/web/motion.js
  if node --test proofs/hegel/motion.test.mjs >motion.log 2>&1 ||
     ! grep -q 'Motion disagrees with Dafny' motion.log; then
    tail -20 motion.log >&2
    exit 1
  fi
  echo 'Hegel caught reversed arrow geometry against executable Dafny'
  sed -i 's/x>=152/x>=110/' portable/web/review.js
  if node --test proofs/hegel/mark.test.mjs >mark.log 2>&1 ||
     ! grep -q 'Mark disagrees with Dafny' mark.log; then
    tail -20 mark.log >&2
    exit 1
  fi
  echo 'Hegel caught a shortened gesture accepting a proposal'
fi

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
