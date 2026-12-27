#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
export scratch BLOOD_NO_VERDICT_CACHE=1

caught() {
    set -euo pipefail
    local path=paper/$1.blood filter="$2" pattern="$3" description="$4" work
    work=$(mktemp -d "$scratch/XXXXXX")
    mkdir -p "$work"/{.blood,tests/blood}
    cp workspace.blood package.lock "$work"
    cp -R .blood/pkgs "$work/.blood/"
    cp -R paper "$work/"
    cp -R tests/blood/{setupfixture,oracle} "$work/tests/blood/"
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
    rm -rf -- "$work"
    echo "Blood caught $description"
}
export -f caught

faults=(
    ink/page 'Page refines every edge of History'
        's/== e { return r }/== e { return r+1 }/' 'the wrong retry revision'
    ink/page 'Page refines every edge of History'
        's/if p.by_id.lookup_str(e.id)/if e.base != p.revision() \&\& p.by_id.lookup_str(e.id)/' 'a rebased event ID'
    ink/delivery 'Delivery receipts and full outgoing frames'
        's/ || r.id != l.id//' 'a disclosure on a foreign claim'
    ink/input 'Pen release and interruption'
        's/p.drag = .Releasing$/p.drag = .Idle; return .Release/' 'a synthetic barrel release treated as consent'
    ink/input 'Pointer routing honors'
        's/if dragging { return tablet == p.tablet }/if dragging { return true }/' 'another device stealing a stroke'
    ink/raster 'Coverage composes every split'
        's/let added = (alpha\*.*$/let added = alpha/' 'excess ink on a densely sampled hairline'
    ink/raster 'Wide brush masks match'
        's/0.375,0.125,-0.125,-0.375/-0.375,-0.125,0.125,0.375/' 'reflected samples in a brush pixel'
    ink/raster 'Extra pen samples'
        's/radius > 0.5 && between/radius > 8.0 \&\& between/' 'a rounded midpoint bending a straight stroke'
    clip/encode 'Clipboard colors follow first occurrence'
        's/id = ids\[slot\]/id = ids[slot] \& 254u8/' 'two colors sharing one clipboard index'
    clip/encode 'Color indices include 255'
        's/if rgb.len() == 768/if rgb.len() > 768/' 'a 257th color wrapping to the first index'
    browser/playback 'Private read taps alternate'
        's/(!note || p.reply == "")/(!note || (p.reply == "" \&\& p.audio))/' 'a second tap restarting a device voice'
    browser/saves 'Availability aborts the matching recording'
        's/^        change_scope(mut b,mut out)$/        withdraw(mut b,mut out)/' 'a recording left active after a failed save'
    portal/window 'Every receipt and on-demand answer'
        's/a.stage == .Queued/a.stage != .Unavailable/' 'an answer released before confirmation'
    portal/window 'Transit replays every arrival'
        's/cmd.ticket >= w.ticket/cmd.ticket == w.ticket/' 'a withdrawal forgotten before the request arrived'
    setup/portable 'Project ownership agrees'
        's/if bytes != plugin(folder)/if bytes == "" \&\& bytes != plugin(folder)/' 'a foreign link treated as owned'
    portal/tools 'Line tools refine all reachable grants'
        's/target != (a.snap.ink.stroke_id ?? 0).to_u64()/target == 0/' 'a retargeted proposal'
    store/journal 'Locked journal and the acknowledged directory'
        's/if !j.synced_name {/if j.synced_name {/' 'a lost first acknowledgement'
    store/picker 'Picker title, highlighted row'
        's/p.selected = -1$/p.selected = 0/' 'a field edit submitted to the wrong paper'
    practice/controls 'Practice replays the page controls'
        's/if d.preview || !d.path.is_empty() { return }/if (d.preview \&\& op != .Save) || !d.path.is_empty() { return }/'
        'a practice preview leaked into a download'
    app/layout 'A click on Cancel in linked Help'
        's/a.launch.mode != .Conversation && //' 'a linked paper offering to open another one'
    app/main 'A linked chat needs its 64 character key'
        's/^        if !store.valid_key.*$//' 'a linked chat opened without its full key'
    app/share 'A share lasts five minutes'
        's/>= LIFETIME }/> LIFETIME }/' 'a share outliving its five minutes'
    android/bridge 'Touch samples carry contact IDs'
        's/ || id > 31.0//' 'a contact ID past the last finger'
    browser/contacts 'A touch taken away ends a recording only if its own gesture started it'
        's/if followed && g.spoke/if followed/' 'a resting palm ending a recording'
    browser/contacts 'A gesture that finished its recording'
        '/^    g.spoke = false$/d' 'a finished gesture ending the next recording'
    browser/contacts 'With a screen reader a touch taken away'
        's/if followed && g.spoke/if g.spoke/' 'an ignored touch ending a recording'
    browser/contacts 'Taking a palm away leaves the pen stroke'
        's/if !followed { return }//' 'a resting palm erasing the pen stroke'
    client/binding 'An expired discovery and late acknowledgements'
        's/now < g.expires/now <= g.expires/' 'a chat reading a picture after its deadline'
    browser/preview 'Each answer to a poll has its own notice'
        's/|| report.delivery == "uncertain" {$/{/' 'an uncertain delivery that goes unreported'
    client/delivery 'A refused prompt spends the claim'
        '/c.link.id != id { return .Idle }$/{n;/c.link.phase = .Complete/d;}' 'a second prompt posted under a spent claim'
    client/delivery 'A drawing is claimed only while'
        's/c.enabled && online && chat/c.enabled \&\& chat/' 'a drawing claimed while the connection is down'
    client/state 'Paper opens only from a named chat'
        's/ || c.link.session != chat//' 'paper launched from another chat'
    clip/encode 'The largest picture the app exports'
        's/1601/1600/' 'the largest picture losing its palette'
    host/http 'The page key and origin are both mandatory'
        's/if token != secret || origin != ORIGIN/if token != secret/' 'a page request from another website'
    host/resources 'A damaged byte in the packed'
        's/if std.enc.hex_str(hash\[0..32\]) != digest { fail damaged() }/let _ = std.enc.hex_str(hash[0..32]) != digest/'
        'a damaged launcher resource served to the browser'
    host/resources 'A resource listed outside'
        's/ || entry.size > bundle.size-entry.start//' 'a resource reaching past the packed contents'
    host/resources 'The launcher refuses a missing, malformed'
        's/ || directory > 1048576//' 'an oversized resource directory'
    host/speaker 'A configured voice address that no longer belongs'
        's/^        require_local(fd,addr)?$//' 'reply text sent to another machine'
    ink/request 'A copied request opens with the sentence'
        's/"Read my Inkmosphere image "/"Look at my Inkmosphere image "/' 'a reworded request that installed plugins cannot read'
    ink/review 'A reply refuses every hidden'
        's/(c >= 0x202a && c <= 0x202e) || //' 'a reply that reverses its own words'
    ink/review 'An upright line or a paper that already moves'
        's/if !p.valid(change) { fail .*$//' 'a preview of motion on an upright line'
    mobile/touch 'Touches without a finite position and a 33rd finger'
        's/frame.len > 32/frame.len > 33/' 'a 33rd finger'
    pipe/outbox 'The chat pipe holds eight unsent frames'
        's/o.rows.len() == 8/o.rows.len() == 9/' 'a longer queue to a stalled chat'
    pipe/outbox 'Frames cross the chat pipe unchanged'
        's/row\[o.progress..row.len\]/row/' 'a frame repeated after a partial write'
    portal/tools 'Each share state allows exactly its own tools'
        's/.Offered | .Unavailable | .Uncertain => return false/.Offered => return false\n        .Unavailable | .Uncertain => true/'
        'tools left usable after a failed delivery'
    portal/tools 'Only a share that can be answered'
        's/if allows(a,.Reply) || allows(a,.ProposeEdit) {/if true {/' 'a read ID given out for a copied drawing'
    protocol/audio 'Privacy gate discards'
        's/VOICE_SECONDS: u64 = 30/VOICE_SECONDS: u64 = 60/' 'a minute of recorded audio'
    setup/links 'The plugin, menu entry and Codex settings match'
        '/^\/\/ Managed by/d' 'a line lost from the installed plugin'
    setup/package_files 'Native and portable setup replace links'
        's/old.build < current.build/old.build != current.build/' 'an older package replacing a newer one'
    setup/portable 'Portable setup refuses links from 0.5.1'
        's/digest(join(folder,"opencode\/connected.mjs"))? != .* {$/false {/' 'a changed adapter treated as our own'
    store/journal 'A paper replaced by another file refuses'
        's/ || replaced { fail/ { fail/' 'ink written to a file nobody can open'
    store/journal 'Reopening a refused paper takes'
        '/lock(j.fd,.Unlock)/d' 'a refused paper that opens again only after the app quits'
    store/journal 'Reopening a refused paper takes'
        's/if !j.poisoned { return }//' 'a healthy drawing dropped for a damaged file'
    store/journal 'Reopening a refused portable paper'
        's/open_file(j.path,j.portable)?/open_file(j.path,false)?/' 'a portable paper that only the launcher can recover'
    host/server 'Loading the page again opens a paper'
        '/book.reopen_failed()?/d' 'a page reload that keeps refusing ink'
    ink/arrow 'One rule finds the tip of an arrow'
        's/for reversed in \[false,true\] {/for reversed in [false] {/' 'a second head on an arrow drawn head first'
    ink/arrow 'Ordinary strokes of any size, angle and pen speed'
        's/if first \&\& distance/if distance/' 'a check mark taken for an arrow'
    ink/arrow 'An arrow drawn from either end at any angle'
        's/first_peak(points,reversed),false/farthest(points,reversed),false/' 'a second head on an arrow whose pen passed the tip'
    ink/arrow 'The number 9 and a row of loops'
        '/if !outward \&\& !retraced/d' 'the number 9 taken for an arrow'
    ink/arrow "The desktop's right-pointing rule"
        's/ || magnitude(end.y-tip.y) <= limit//' 'a line with one wing moving on the desktop'
    ink/arrow 'Lines, loops, letters, marks'
        's/ || tip.distance(end) > span\*0.48//;s/if distance > span\*0.48 { return .None }//' 'a sideways letter T taken for an arrow'
    ink/arrow 'A drawn head starts near the tail'
        's/if a.reversed { line.reverse() }//' 'an arrow drawn head first moving backwards'
    browser/paint 'The web paper plays exactly the arrows'
        's/if b.arrows\[i\].is_none() { continue }/if b.arrows[i] is .Some(a) \&\& a.reversed { continue }/' 'the web paper and the shared picture disagreeing about an arrow'
    browser/paint 'A kept motion on a left-pointing arrow drawn head first'
        's/^.*if arrow.reversed \&\& !reveal.*$//' 'a left-pointing arrow drawn head first running to the right'
    practice/sheet 'Practice plays an arrow drawn from either end'
        's/is .Some(a) { .Some(a.route/is .Some(a) \&\& !a.reversed { .Some(a.route/' 'practice ignoring an arrow drawn head first'
    app/canvas 'A left, up or down arrow moves its own head'
        '/original.is_none() \&\& ink.drawn_arrow/d' 'a desktop arrowhead leaving its own line'
    app/canvas 'An arrow with a head at both ends'
        's/let original = ink.rightward_arrow(points)/let original = ink.drawn_arrow(points)/' 'a two-headed desktop arrow turning around'
    app/canvas 'The head of a bent arrow goes around the bend'
        's/let trail = a.trail(points,t)/let trail = a.route(points)/' 'a bent desktop arrow inked ahead of its head'
    app/canvas 'A moving arrowhead leaves the strokes'
        '/Gtk.restore(cr)/d' 'strokes painted after an arrowhead shifted with it'
    browser/paint 'A kept motion on an upright arrow'
        's/line\[0\].x > line/line[0].x >= line/' 'an upright arrow running backwards'
    models/motion 'Motion adds no head to an arrow drawn from either end'
        's/if m.rightward \&\& a.unit/if a.unit/' 'a Motion model that forgets left and vertical arrows'
    client/delivery 'Only the current window can cancel'
        's/if c.link.window == window { close(mut c) }/close(mut c)/' 'an old window ending the current link'
    setup/files 'Setup follows a linked home'
        's/try { std.sys.Fs.resolve(path)? } catch { _ => fail ink.err("Check your home directory.") }/path/' 'an installer refusing a linked home folder'
    setup/files 'Setup follows a linked home'
        '/"$named\/\/"/d' 'a menu entry written outside the home folder'
)
printf '%s\0' "${faults[@]}" | xargs -0 -n 4 -P "$(nproc)" bash -c 'caught "$@"' _

if [[ $* != --native ]]; then bash proofs/hegel/controls.sh; fi
