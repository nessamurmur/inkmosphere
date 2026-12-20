// Use the evaluator pinned by quint/package-lock.json. Compile each model once
// per suite and pass its immutable values between calls, including callbacks.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {createRequire} from "node:module"

const require = createRequire(new URL("../../quint/package.json", import.meta.url))
const {parse, newIdGenerator, fileSourceResolver} = require("@informalsystems/quint")
const {Builder, buildDef} = require("@informalsystems/quint/dist/src/runtime/impl/builder")
const {Context} = require("@informalsystems/quint/dist/src/runtime/impl/Context")
const {rv} = require("@informalsystems/quint/dist/src/runtime/impl/runtimeValue")
const {newTraceRecorder} = require("@informalsystems/quint/dist/src/runtime/trace")
const {newRng} = require("@informalsystems/quint/dist/src/rng")

const models = new Map()
function model(name) {
  if (models.has(name)) return models.get(name)
  const path = "quint/" + name + ".qnt"
  const source = fileSourceResolver().lookupPath(".", path)
  const {modules, table, errors} = parse(newIdGenerator(), path, source, readFileSync(path, "utf8"))
  assert.deepEqual(errors, [])
  const builder = new Builder(table, false)
  const rng = newRng(42n)
  const ctx = new Context(newTraceRecorder(0, rng), rng.next, builder.varStorage)
  const ops = {}
  for (const def of modules.find(m => m.name === name).declarations) {
    if (def.kind !== "def" || !["puredef", "pureval"].includes(def.qualifier)) continue
    const value = buildDef(builder, def)(ctx).unwrap()
    ops[def.name] = def.qualifier === "pureval" ? value :
      (...args) => value.toArrow()(ctx, args).unwrap()
  }
  models.set(name, ops)
  return ops
}

const {mkInt: num, mkBool: bool, mkList: list} = rv
const record = fields => rv.mkRecord(Object.entries(fields))
const variant = (name, value = rv.mkTuple([])) => rv.mkVariant(name, value)
const point = xy => rv.mkTuple(xy.map(num))
const path = points => list(points.map(point))
const fields = value => value.toOrderedMap().toObject()
const int = value => Number(value.toInt())
const points = value => Array.from(value, xy => Array.from(xy, int))

const actions = {animate_arrow_right:"ArrowRight", animate_left_to_right:"Reveal",
  unclear:"Unclear", unsupported:"Unsupported"}

function project(page) {
  const {revision, ink, effect} = fields(page)
  const [kind, payload] = effect.toVariant()
  const strokes = Array.from(ink, stroke => ({id:int(fields(stroke).id), points:points(fields(stroke).points)}))
  const animation = kind === "Still" ? null : {stroke_id:int(fields(payload).stroke),
    action:fields(payload).arrow.toBool() ? "animate_arrow_right" : "animate_left_to_right"}
  return {revision:int(revision), strokes, animation}
}

function review(strokes, target, proposal, approve) {
  const {receive, decide, undo} = model("Review")
  const ink = list(strokes.map((line,i) => record({id:num(i+1), points:path(line)})))
  const page = record({ink, effect:variant("Still"), revision:num(strokes.length)})
  const offer = record({revision:num(proposal.revision), stroke:num(proposal.stroke_id),
    kind:variant(actions[proposal.action])})
  const shown = receive(record({page, target:num(target), draft:variant("None")}), offer)
  const final = decide(shown, bool(approve))
  const retry = decide(receive(final, offer), bool(approve))
  const kept = project(fields(final).page)
  return {preview:fields(shown).draft.toVariant()[0] === "Preview", before:project(fields(shown).page),
    final:kept, retry:project(fields(retry).page), undo:kept.animation && project(undo(fields(final).page))}
}

function preview_ink(origin, size, revision, line) {
  const {showInk, translateInk} = model("Ink")
  const pic = record({origin:point(origin), w:num(size[0]), h:num(size[1]), revision:num(1)})
  const offer = record({revision:num(revision), points:path(line)})
  return showInk(pic, offer).toBool() ? points(translateInk(pic, offer)) : null
}

function mark(paths, elapsed, same, live) {
  const {beginCheck, traceCheck, endCheck, reviewMark} = model("Mark")
  const group = list(paths.map(line => {
    const prefix = line.slice(0,-1).reduce((p,[x,y]) => traceCheck(p,num(x),num(y)), beginCheck)
    return endCheck(prefix, ...line.at(-1).map(num))
  }))
  return int(reviewMark(num(1), num(same ? 1 : 2), bool(live), num(elapsed), group, group))
}

function playback(events) {
  const {initial, hearStep} = model("Answer")
  let state = initial
  return events.map(([event,job]) => {
    state = hearStep(state, num(event), num(job))
    const {latest, audible, starts} = fields(state)
    return [int(latest), audible.toBool(), int(starts)]
  })
}

function voice(inputs) {
  const {initial, listen} = model("Voice")
  const waiting = [], captures = new Map()
  let state = initial
  return inputs.map(key => {
    const phase = fields(state).phase.toVariant()[0]
    if (["oldest","latest","fail"].includes(key)) {
      const job = key === "latest" ? waiting.pop() : waiting.shift()
      state = listen(state, variant("Complete", record({job:job ?? num(0), success:bool(key !== "fail")})))
    } else if (key !== "Talk" || phase === "Idle") {
      state = listen(state, variant(key === "Talk" ? "Start" : key))
      const ticket = fields(state).ticket
      if ((key === "Start" || key === "Talk") && phase === "Idle") captures.set(int(ticket), captures.size+1)
      if ((key === "Stop" && phase === "Recording") || key === "Talk") waiting.push(ticket)
      if (key === "Talk") state = listen(state, variant("ReleaseToChat"))
    }
    const now = fields(state).phase.toVariant()[0]
    return [captures.size, int(fields(state).sends), captures.get(int(fields(state).note)) ?? 0,
      now === "Recording", now === "Decoding" || now === "ForChat"]
  })
}

function binding(succeed, order, age) {
  const {initial, submit, settle, mayUse} = model("Binding")
  let entry = succeed.reduce(b => submit(b, num(1), num(0)), initial)
  const access = time => [1,2].map(chat => mayUse(entry, num(chat), num(time)).toBool())
  const replies = order.map(i => {
    entry = settle(entry, record({attempt:num(i+1), success:bool(succeed[i])}))
    return access(0)
  })
  return [...replies, access(age)]
}

function reference(current, active, probes) {
  const {initial, offerReference} = model("Binding")
  const entry = record({...fields(initial), attempt:num(current), active:bool(active)})
  return probes.map(([chat,now,marker,tool]) =>
    offerReference(entry, num(chat), num(now), num(marker), bool(tool)).toBool())
}

function crop([a,b], [left,top,right,bottom]) {
  const {clip} = model("Crop")
  const piece = points(clip(record({a:point(a), b:point(b)}),
    record({left:num(left), top:num(top), right:num(right), bottom:num(bottom)})))
  // A corner touch or two endpoints rounding to one pixel produce one sample.
  if (piece.length && piece[0].every((v,i) => v === piece[1][i])) return [piece[0]]
  return piece
}

function motion(route, times) {
  const {scale, travelled, legAt, arrowhead} = model("Motion")
  const factor = int(scale)
  let total = 0
  const legs = list(route.slice(1).map(([x,y], i) => {
    const [a,b] = route[i]
    const dx = x-a, dy = y-b
    const length = Math.sqrt(dx*dx + dy*dy)
    assert.ok(length > 0 && Number.isInteger(length) && (5*dx)%length === 0 && (5*dy)%length === 0)
    const leg = record({origin:point([a*factor,b*factor]), unit:point([5*dx/length,5*dy/length]),
      start:num(total), length:num(length)})
    total += length
    return leg
  }))
  return times.map(t => {
    const distance = travelled(num(total), num(t))
    const leg = legAt(legs, distance)
    const {left, tip, right} = fields(arrowhead(leg, num(total), distance))
    return [left,tip,right].map(p => Array.from(p, n => int(n)/factor))
  })
}

export const operations = {crop, motion, review, preview_ink, mark, playback, voice, binding, reference}
