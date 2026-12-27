# Executable specifications in Blood

These models depend only on `std` and the pinned [verify library](https://github.com/anomalyco/blood/tree/v0.0.20/pkg/verify).
They have no file, network or clock capabilities. Run from the checkout root
with Blood 0.0.20 and Clang 16 or later.

```sh
blood pkg fetch
BLOOD_NO_VERDICT_CACHE=1 blood test --engine native paper/models --timeout 300
blood check paper/models
blood lint paper/models
```

Every graph uses exhaustive exploration with deadlock checking. A safety
violation, a bounded or unknown result, or a different number of reachable
states fails the test. The independent [Quint specifications](../../quint/README.md)
give the comparison counts. Equality of counts alone cannot establish that
two implementations behave identically.

| Blood model | Distinct states | Finite domain |
| --- | ---: | --- |
| [History](history.blood) | 28,196 | Five accepted events plus retries, stale bases, conflicts and invalid changes |
| [Tablet](tablet.blood) | 19,657 | Two fingers and a stylus or eraser, first three sample sources |
| [Journal](journal.blood) | 12,577 | Two writers, two decoders, two event values, at most three records, a name that goes missing or leads to a copy |
| [Review](review.blood) | 159 | Two lines, three target choices, six offers |
| [Ink](ink.blood) | 160 | Two origins, two revisions, five paths, both approval choices |
| [Mark](mark.blood) | 169 | Seven pen positions and reset, timed agreement on release |
| [Voice](voice.blood) | 2,957 | Four tickets, late and repeated completions, two outcomes |
| [Answer](answer.blood) | 335 | Four playback jobs, repeated and out-of-order callbacks |
| [Binding](binding.blood) | 31 | Three requests, owner and other chat, expiry boundary |
| [Crop](crop.blood) | 1,250 | Every ordered pair of grid points from −1 to 3 against two boxes |
| [Motion](motion.blood) | 216 | Eight signed directions, three lengths, nine times |
| [Delivery](delivery.blood) | 773 | Three offers, four possible receipt IDs and explicit revocation |
| [Pairing](pairing.blood) | 46 | Two device transports, failed and late handshakes, disconnect and removal of the tunnel |
| [Swipe](swipe.blood) | 162 | At most four simultaneous contacts, time windows, partial lifts, axis changes and cancellation |
| [Line](line.blood) | 294 | Image reads, wrong recipients, six classes of malformed proposals, four supported replies, withdrawal and one-shot release |
| [Practice](practice.blood) | 3,060 | Playback, a pending sketch or review, editing and downloads with two undo slots and eviction |
| [Barrel](barrel.blood) | 25 | Voice button release, interruption and independent draining of the queued tablet input |
| [Pointer](pointer.blood) | 52 | Mouse and tablet capture, out-of-range events, emulation, cancellation and focus changes |
| [Picker](picker.blood) | 57 | Field edits, keyboard selection, Open and Save a copy with personal, listed, new or invalid names |
| [WebView](webview.blood) | 92 | Foreground and background, one permission prompt, local and linked sessions, nine callbacks including renderer loss |
| [Transit](transit.blood) | 91 | Three submissions in one tab, delivery and cancellation in any order, including repeated arrivals and late claims |
| [Coverage](coverage.blood) | 3,110 | Every partition of a centered one-pixel line into samples on a 1/64 pixel grid |
| [Clipboard](clipboard.blood) | 31 | Two drawings, either saved image or another clipboard owner, five operations including refused copies |
| [Availability](availability.blood) | 176 | Opening, seeding, editing and failed storage with a pending pen stroke and four dictation states |
| Total | 73,676 | Separate graphs |

History checks 398,406 edges. TLC's count of 454,593 includes the
initial state and 56,186 overlapping branches of the disjunctive guard.
The Blood test computes the overlap from each reachable state.

Coverage tracks remaining white as the samples cross a pixel. There
are 59,920 ways to add a sample from a reachable state and 109 completed
states that reset to a fresh pixel. Every partition must contribute at
least 136 of 255 levels of ink when complete. No prefix can be darker
than a single pass over the same fraction. Curves, color and off-center
strokes need separate checks against rendered pictures.

Journal lets another program rename, delete or replace an open paper. A
save goes through while the name is missing and is refused once the name
leads to another file. The check runs before the write, so a replacement
that lands between the two can still lose that one edit.

Motion also lists 48 drawn arrows in eight directions, three sizes and
both pen directions. Each keeps a single head in a shared picture.
[Arrow tests](../ink/arrow_tests.blood) draw all 48, count the heads in the
picture and try ordinary strokes that must never pass for an arrow.

For wider strokes [Brush](brush.blood) specifies a pixel's 16 sample
positions using exact integer coordinates. It checks 81 × 81 endpoint
pairs at 12 radii. Painting the two halves, reversing the stroke, or
adding a sample at the midpoint must give the same mask. Increasing the
radius must retain every painted sample. This is a finite function check
outside the state graphs. The [renderer tests](../ink/brush_tests.blood)
compare all 78,732 masks, then try 12,000 longer and shorter segments in
both directions. They also compare actual pixels at a scale where rounding
the midpoint used to change a straight stroke.

## Progress and negative controls

Four `LeadsTo` properties use weak fairness. A pending voice ticket
eventually returns to idle if the selected completion keeps getting a
chance to run. Playback eventually stops under fair finish callbacks.
The active prompt receives its own reply or becomes inactive under fair
settlement. Journal recovery reaches opened, busy or refused under fair
opens. None guarantees that a device or server will answer.

Safety controls require a violation of the named law. Progress controls
require a liveness counterexample with a cycle. The tests include faults
such as sending a prompt twice, completing an old recording, accepting a
stale share, dropping a complete frame, ignoring the lock and continuing
after a failed sync. [Additional policies](protocols.blood) cover the
finite link, delivery and readback cases previously checked in Erlang.
They sample the full 32-bit revision range with explicit overflow checks.

The first twelve models have supplementary Quint specifications. The
remaining eleven were written directly in Blood. [Line tests](../portal/line_tests.blood)
replay the shortest sequence that reaches each state through the real
window. They check all 12,348 outgoing transitions, then vary the page
revision and target in 2,500 generated conversations. [Swipe tests](../mobile/swipe_tests.blood)
use the same method with touch input. [Installation tests](../setup/ownership_tests.blood)
check all eight ownership decisions against real link planning and file
operations on a memory filesystem. [Practice tests](../practice/practice_tests.blood)
replay 45,900 control transitions, check the full hundred-entry history and
try 2,000 combinations of interruption, pointer identity and time.
[Pen tests](../ink/input_tests.blood) check all 200 Barrel and 520 Pointer
transitions. The [Wayland replay](../../tests/blood/tablet.py) exercises
the corresponding GTK input paths, including a synthetic button release
in the same frame as proximity loss.
[Picker tests](../store/picker_tests.blood) check all 513 transitions
with concrete Unicode titles, whitespace and invalid path components.
[The field replay](../../tests/blood/titles.py) sends keystrokes and
clipboard data to GTK and reads back the files created on disk.
The [model oracle](../../tests/blood/oracle/main.blood) exports all 90
distinct WebView transitions with `blood run --dev oracle.main -- --webview`.
The two other states initialize the local and linked activities.
Use `blood run --dev oracle.main -- --playback` for the shortest paths to
all 335 Answer states and their 3,361 choices. [Device playback](../../portable/tests/device_playback.test.mjs)
replays those paths through the compiled Wasm and JavaScript player with
simulated Android and Apple callbacks, including late completions.
[Availability tests](../browser/availability_tests.blood) replay 175
edges from 20 control states. The model allows one outstanding write.
Generated tests extend the queue and vary the failing write, pen input,
voice callbacks and five hosting configurations. The [packaged editor
test](../../tests/blood/availability.py) checks the microphone track,
visible strokes and durable journal after a rejected save.
[Transit tests](../portal/transit_tests.blood) replay 819 edges each in
linked and clipboard mode. [Chromium](../../tests/blood/transit.py)
holds requests and responses across Esc to check the real launcher.
The [X11 clipboard driver](../../tests/blood/clipboard.py) uses
`oracle.main --clipboard` to replay 30 transitions. It checks dimensions
and pixel content on every readable snapshot and transfers ownership
to another window on the same private display.
The [palette reference](palette.blood) separately specifies the order of
colors in an indexed PNG. A transparent pixel or more than 256 distinct
colors requires the original encoder. This is a mathematical reference
for a single snapshot, separate from the clipboard ownership graph.

`verify.property` uses deterministic tapes and shrinking for longer and
larger cases. These tests add sampled evidence beyond the finite graphs.
The models abstract away real filesystem operations, rendered pixels,
process lifetimes, physical input timing and device reliability. Application
tests must check those boundaries separately.
