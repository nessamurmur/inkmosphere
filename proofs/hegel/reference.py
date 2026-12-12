"""Line protocol adapters for the verified Dafny functions and worker fixture."""
import json
import sys
from fractions import Fraction
from math import isqrt
from pathlib import Path

# The runner supplies only this build's translated Dafny files.
sys.path.insert(0, sys.argv[1])
import module_ as d
from module_ import default__ as model

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "examples/worker"))
from check_model import initial, step

ACTIONS = {
    "animate_arrow_right": d.Action_ArrowRight(),
    "animate_left_to_right": d.Action_Reveal(),
    "unclear": d.Action_Unclear(),
    "unsupported": d.Action_Unsupported(),
}


def project(page):
    effect = page.effect
    motion = None if effect.is_Still else {
        "action": "animate_arrow_right" if effect.arrow else "animate_left_to_right",
        "stroke_id": effect.stroke,
    }
    ink = [dict(id=s.id_, points=s.points) for s in page.ink]
    return dict(revision=page.revision, strokes=ink, animation=motion)


def review(strokes, target, proposal, approval):
    ink = [d.Stroke_Stroke(i+1, [d.Point_Point(*p) for p in path])
           for i, path in enumerate(strokes)]
    page = d.Page_Page(ink, d.Playback_Still(), len(ink))
    view = d.Review_Review(page, target, d.Draft_None())
    offer = d.Offer_Offer(proposal["revision"], proposal["stroke_id"], ACTIONS[proposal["action"]])
    shown = model.Receive(view, offer)
    final = model.Decide(shown, approval)
    retry = model.Decide(model.Receive(final, offer), approval)
    return dict(preview=shown.draft.is_Preview, before=project(shown.page),
                final=project(final.page), retry=project(retry.page),
                undo=None if final.page.effect.is_Still else project(
                    model.Undo(final.page, final.page.revision)))


def voice(inputs):
    state = d.Voice_Voice(d.Phase_Idle(), 0, 0, 0)
    waiting = []
    captures = {}
    result = []
    for key in inputs:
        if key == "Talk":
            if state.phase.is_Idle:
                state = model.Listen(state, d.Input_Start())
                captures[state.ticket] = len(captures) + 1
                waiting.append(state.ticket)
                state = model.Listen(state, d.Input_ReleaseToChat())
            result.append([len(captures), state.sends, captures.get(state.note, 0),
                           state.phase.is_Recording, state.phase.is_Decoding or state.phase.is_ForChat])
            continue
        if key in ("oldest", "latest", "fail"):
            ticket = waiting.pop(-1 if key == "latest" else 0) if waiting else 0
            event = d.Input_Complete(ticket, key != "fail")
        else:
            event = getattr(d, "Input_" + key)()
        old = state
        state = model.Listen(state, event)
        if event.is_Start and old.phase.is_Idle:
            captures[state.ticket] = len(captures) + 1
        if event.is_Stop and old.phase.is_Recording:
            waiting.append(old.ticket)
        result.append([len(captures), state.sends, captures.get(state.note, 0),
                       state.phase.is_Recording, state.phase.is_Decoding or state.phase.is_ForChat])
    return result


def preview_ink(origin, size, revision, points):
    pic = d.Picture_Picture(d.Point_Point(*origin), *size, 1)
    offer = d.InkOffer_InkOffer(revision, [d.Point_Point(*p) for p in points])
    if model.ShowInk(pic, offer):
        return list(model.TranslateInk(pic, offer))
    return None


def binding(succeed, order, age):
    reserved = d.Binding_Binding(1, 300000, 0, False)
    for _ in succeed:
        reserved = model.Submit(reserved, 1, 0)
    states = []
    for i in order:
        reserved = model.Settle(reserved, d.Reply_Reply(i+1, succeed[i]))
        states.append([model.MayUse(reserved, chat, 0) for chat in (1, 2)])
    return states + [[model.MayUse(reserved, chat, age) for chat in (1, 2)]]


def reference(current, active, probes):
    entry = d.Binding_Binding(1, 300000, current, active)
    return [model.OfferReference(entry, *item) for item in probes]


def playback(events):
    state = d.Player_Player(0, 0, False, 0)
    snapshots = []
    for event, job in events:
        state = model.HearStep(state, event, job)
        snapshots.append([state.latest, state.audible, state.starts])
    return snapshots


def worker(commands):
    system = initial()
    for command in commands:
        system = step(system, command)
    return [item.status for item in system[0]]


def crop(points, limits):
    segment = d.Segment_Segment(*(d.Point_Point(*p) for p in points))
    result = model.Clip(segment, d.Box_Box(*limits))
    if result.is_Empty:
        return []
    return [result.start] if result.start == result.finish else [result.start, result.finish]


def motion(points, times):
    # Integer-length legs let us locate each head exactly, even at a joint.
    legs = []
    total = 0
    for (x, y), (a, b) in zip(points, points[1:]):
        dx, dy = a-x, b-y
        n = isqrt(dx*dx + dy*dy)
        assert n > 0 and n*n == dx*dx + dy*dy
        legs.append((total, n, d.Vec_Vec(x, y), d.Vec_Vec(Fraction(dx, n), Fraction(dy, n))))
        total += n
    frames = []
    for t in times:
        distance = total * min(1, max(0, Fraction(t, 1024)))
        start, _, origin, unit = next(leg for leg in legs if distance <= leg[0] + leg[1])
        head = model.Arrowhead(origin, unit, distance-start, total, distance)
        frames.append([[float(p.x), float(p.y)] for p in head])
    return frames


def check_mark(paths, elapsed, same, live):
    decisions = []
    for path in paths:
        mark = model.BeginCheck()
        for x, y in path[:-1]:
            mark = model.TraceCheck(mark, x, y)
        decisions.append(model.EndCheck(mark, *path[-1]))
    group = d._dafny.Seq(decisions)
    return model.ReviewMark(1, 1 if same else 2, live, elapsed, group, group)


if not __debug__:
    raise RuntimeError("The worker model needs Python assertions")
operations = {"mark": check_mark, "voice": voice, "review": review, "worker": worker, "crop": crop, "playback": playback,
              "binding": binding, "reference": reference, "motion": motion, "preview_ink": preview_ink}
for line in sys.stdin:
    name, *args = json.loads(line)
    print(json.dumps(operations[name](*args), separators=(",", ":")), flush=True)
