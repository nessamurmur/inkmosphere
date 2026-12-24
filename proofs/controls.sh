#!/usr/bin/env bash
# Falsify each law against a broken implementation. Only edit a scratch tree.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work"/{.blood,tests/blood}
cp workspace.blood package.lock "$work"
cp -R .blood/pkgs "$work/.blood/"
cp -R paper "$work/"
cp -R tests/blood/{setupfixture,oracle} "$work/tests/blood/"
export BLOOD_NO_VERDICT_CACHE=1

mutant() {
    local path=paper/$1.blood
    local filter="$2" pattern="$3" description="$4"
    sed "$pattern" "$path" > "$work/$path"
    if cmp -s "$path" "$work/$path" ||
       (cd "$work" && blood test --engine native --timeout 300 -k "$filter") >"$work/test.log" 2>&1 ||
       ! grep -Fq "$filter" "$work/test.log" ||
       ! grep -Eq 'executed=1 .*failed=1 .*refused=0' "$work/test.log" ||
       ! grep -q 'fail cases=' "$work/test.log"; then
        tail -30 "$work/test.log" >&2 || :
        echo "Expected a failing test for $description" >&2
        exit 1
    fi
    cp "$path" "$work/$path"
    echo "Blood caught $description"
}

history="Page refines every edge of History"
mutant ink/page "$history" \
    's/== e { return r }/== e { return r+1 }/' 'the wrong retry revision'
mutant ink/page "$history" \
    's/if p.by_id.lookup_str(e.id)/if e.base != p.revision() \&\& p.by_id.lookup_str(e.id)/' 'a rebased event ID'
mutant ink/delivery "Delivery receipts and full outgoing frames" \
    's/ || r.id != l.id//' 'a disclosure on a foreign claim'
mutant ink/input "Pen release and interruption" \
    's/p.drag = .Releasing$/p.drag = .Idle; return .Release/' 'a synthetic barrel release treated as consent'
mutant ink/input "Pointer routing honors" \
    's/if dragging { return tablet == p.tablet }/if dragging { return true }/' 'another device stealing a stroke'
mutant ink/raster 'Coverage composes every split' \
    's/let added = (alpha\*.*$/let added = alpha/' 'excess ink on a densely sampled hairline'
mutant ink/raster 'Wide brush masks match' \
    's/0.375,0.125,-0.125,-0.375/-0.375,-0.125,0.125,0.375/' 'reflected samples in a brush pixel'
mutant ink/raster 'Extra pen samples' \
    's/radius > 0.5 && between/radius > 8.0 \&\& between/' 'a rounded midpoint bending a straight stroke'
mutant clip/encode 'Clipboard colors follow first occurrence' \
    's/id = ids\[slot\]/id = ids[slot] \& 254u8/' 'two colors sharing one clipboard index'
mutant clip/encode 'Color indices include 255' \
    's/if rgb.len() == 768/if rgb.len() > 768/' 'a 257th color wrapping to the first index'
mutant browser/playback 'Private read taps alternate' \
    's/(!note || p.reply == "")/(!note || (p.reply == "" \&\& p.audio))/' 'a second tap restarting a device voice'
mutant browser/saves 'Availability aborts the matching recording' \
    's/^        change_scope(mut b,mut out)$/        withdraw(mut b,mut out)/' 'a recording left active after a failed save'
mutant portal/window 'Every receipt and on-demand answer' \
    's/a.delivery == "queued"/a.delivery != "unavailable"/' 'an answer released before confirmation'
mutant portal/window 'Transit replays every arrival' \
    's/cmd.ticket >= w.ticket/cmd.ticket == w.ticket/' 'a withdrawal forgotten before the request arrived'
mutant setup/portable 'Project ownership agrees' \
    's/if bytes != plugin(folder)/if bytes == "" \&\& bytes != plugin(folder)/' 'a foreign link treated as owned'
mutant portal/tools 'Line tools refine all reachable grants' \
    's/target != (a.snap.ink.stroke_id ?? 0).to_u64()/target == 0/' 'a retargeted proposal'
mutant store/journal 'Locked journal and the acknowledged directory' \
    's/if !j.synced_name {/if j.synced_name {/' 'a lost first acknowledgement'
mutant store/picker 'Picker title, highlighted row' \
    's/p.selected = -1$/p.selected = 0/' 'a field edit submitted to the wrong paper'
mutant practice/controls 'Practice replays the page controls' \
    's/if d.preview || !d.path.is_empty() { return }/if (d.preview \&\& op != .Save) || !d.path.is_empty() { return }/' \
    'a practice preview leaked into a download'

if [[ $* != --native ]]; then bash proofs/hegel/controls.sh; fi
