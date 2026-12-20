module Tablet {
  type Tool = Stylus | Eraser | NoPen
  type Drag = Idle | Dot | Line | Erasing
  type Pen = { near: bool, positioned: bool, tool: Tool, drag: Drag }
  type Contacts = { down: Set[int], pen: Tool, path: List[int], navigating: bool }
  type Event = Start | ProximityIn(Tool) | Hover | TipDown(Tool) | TipMove | TipUp
    | ProximityOut | SurfaceLeave | CancelDrag | FocusLost
    | Begin(int) | Move(int) | End(int) | BeginPen(Tool) | CancelContacts
  type Effect = Stroke | TouchStroke(List[int]) | Erase | Pinch
  type State = { tablet: Pen, contacts: Contacts, out: List[Effect] }
  type TraceStep = Init | Deliver({ event: Event })

  var state: State
  var before: State
  var last: Event
  var commits: int
  var traceStep: TraceStep

  pure val idle: Pen = { near: false, positioned: false, tool: Stylus, drag: Idle }
  pure val empty: Contacts = { down: Set(), pen: NoPen, path: [], navigating: false }
  pure val initial: State = { tablet: idle, contacts: empty, out: [] }

  action init = all {
    state' = initial, before' = initial, last' = Start, commits' = 0, traceStep' = Init
  }

  pure val tipEvents = Set(ProximityIn(Stylus), ProximityIn(Eraser), Hover,
    TipDown(Stylus), TipDown(Eraser), TipMove, TipUp, ProximityOut, SurfaceLeave,
    CancelDrag, FocusLost)

  // Contacts in core/src/contact.rs. Fingers have IDs 0 and 1. A pen uses 2.
  pure val penId = 2
  pure val events = tipEvents.union(Set(Begin(0), Begin(1), BeginPen(Stylus),
    BeginPen(Eraser), Move(0), Move(1), Move(penId), End(0), End(1), End(penId), CancelContacts))

  pure def begin(c: Contacts, id: int, tool: Tool): Contacts = {
    val added = { ...c, down: c.down.union(Set(id)) }
    if (c.down.contains(id)) c
    else if (c.pen != NoPen) added
    else if (tool != NoPen)
      { ...added, pen: tool, path: if (tool == Eraser) [] else [id] }
    else if (added.down.size() > 1) { ...added, path: [], navigating: true }
    else { ...added, path: [id] }
  }

  pure def draws(c: Contacts, id: int): bool =
    (c.pen == Stylus and id == penId) or (c.pen == NoPen and not(c.navigating))

  // Retain the source of the first three distinct samples.
  pure def moved(c: Contacts, id: int): Contacts =
    if (draws(c, id) and c.path.length() < 3) { ...c, path: c.path.append(id) }
    else c

  pure def finish(s: State, id: int): State = {
    val c = s.contacts
    val remaining = c.down.exclude(Set(id))
    val after = { ...c, down: remaining, navigating: remaining != Set() }
    if (not(c.down.contains(id))) s
    else if (c.pen == Eraser and id == penId)
      { ...s, contacts: { ...after, pen: NoPen }, out: [Erase] }
    else if (draws(c, id))
      { ...s, contacts: { ...after, pen: NoPen, path: [] },
        out: [TouchStroke(moved(c, id).path)] }
    else { ...s, contacts: after }
  }

  pure def inking(d: Drag): bool = d == Dot or d == Line

  // TipUp finishes either drag. Raw ProximityOut only sends ink.
  pure def lift(s: State): State = {
    val d = s.tablet.drag
    { ...s, tablet: { ...s.tablet, drag: Idle, positioned: true },
      out: if (inking(d)) [Stroke] else if (d == Erasing) [Erase] else [] }
  }

  pure def leave(s: State): State =
    { ...s, tablet: { ...idle, tool: s.tablet.tool },
      out: if (inking(s.tablet.drag)) s.out.append(Stroke) else s.out }

  // TabletState::apply, cancel_drag and cancel in src/ui/tablet.rs.
  pure def apply(s: State, e: Event): State = {
    val p = s.tablet
    val c = s.contacts
    match e {
      | ProximityIn(t) => { ...s, tablet: { ...p, near: true, tool: t } }
      | Hover => { ...s, tablet: { ...p, positioned: true } }
      | TipDown(t) => {
          val d = if (p.drag != Idle) p.drag else if (t == Eraser) Erasing else Dot
          { ...s, tablet: { near: true, positioned: true, tool: t, drag: d } }
        }
      | TipMove => { ...s, tablet: { ...p, positioned: true,
          drag: if (inking(p.drag)) Line else p.drag } }
      | TipUp => lift(s)
      | ProximityOut => leave(s)
      | SurfaceLeave => leave(if (p.drag != Idle) lift(s) else s)
      | CancelDrag => { ...s, tablet: { ...p, drag: Idle } }
      | FocusLost => { ...initial, tablet: { ...idle, tool: p.tool } }
      | Begin(id) => { ...s, contacts: begin(c, id, NoPen) }
      | BeginPen(t) => { ...s, contacts: begin(c, penId, t) }
      | Move(id) =>
          if (not(c.down.contains(id))) s
          else if (c.pen == NoPen and c.navigating and c.down.size() == 2)
            { ...s, out: [Pinch] }
          else { ...s, contacts: moved(c, id) }
      | End(id) => finish(s, id)
      | CancelContacts => { ...s, contacts: empty }
      | Start => s
    }
  }

  pure def strokeCount(outputs: List[Effect]): int =
    outputs.select(o => o == Stroke).length()

  // Outputs belong to one input, including both events of a surface leave.
  val current = { ...state, out: [] }

  action record(e: Event, result: State): bool = {
    val starts = state.tablet.drag == Idle and Set(TipDown(Stylus), TipDown(Eraser)).contains(e)
    all {
      state' = result, before' = current, last' = e,
      commits' = (if (starts) 0 else commits) + strokeCount(result.out),
      traceStep' = Deliver({ event: e })
    }
  }

  action send(e: Event): bool = record(e, apply(current, e))

  action step = {
    nondet e = events.oneOf()
    send(e)
  }

  val pen = state.tablet
  val touch = state.contacts
  val prev = before.contacts
  val stroke = strokeCount(state.out) > 0
  val contactStroke = state.out.select(o => match o {
    | TouchStroke(_) => true
    | _ => false
  }).length() > 0

  // Count across repeated ups and leaves until the next accepted down.
  invariant oneStroke = commits <= 1

  invariant onlyOnRelease = and {
    stroke implies (inking(before.tablet.drag) and Set(TipUp, ProximityOut, SurfaceLeave).contains(last)),
    contactStroke implies (prev.path.length() > 0 and prev.down.contains(prev.path.head())
      and last == End(prev.path.head()))
  }

  invariant stylusOwnsPath = touch.pen == Stylus implies
    (touch.path != [] and touch.path.indices().forall(i => touch.path.nth(i) == penId))

  invariant cancelCommitsNothing = and {
    Set(CancelDrag, FocusLost).contains(last) implies
      (state.out == [] and pen.drag == Idle and (before.tablet.drag != Idle implies commits == 0)),
    Set(CancelContacts, FocusLost).contains(last) implies (state.out == [] and touch == empty)
  }

  // A duplicate down updates tool metadata, but the existing drag owns the path.
  invariant eraserNeverInks = and {
    (last == TipDown(Eraser) and before.tablet.drag == Idle) implies (pen.drag == Erasing and not(stroke)),
    before.tablet.drag == Erasing implies (not(inking(pen.drag)) and not(stroke)),
    (last == BeginPen(Eraser) and prev.pen == NoPen) implies touch.pen == Eraser,
    touch.pen == Eraser implies touch.path == [],
    (prev.pen == Eraser or touch.pen == Eraser) implies not(contactStroke)
  }

  invariant leaveClearsPending = Set(ProximityOut, SurfaceLeave, FocusLost).contains(last)
    implies (pen.drag == Idle and not(pen.near) and not(pen.positioned))

  invariant secondFingerNavigates = and {
    (prev.pen == NoPen and prev.down.size() == 1 and
      Set(0, 1).exclude(prev.down).exists(id => last == Begin(id))) implies
      (touch.down == Set(0, 1) and touch.pen == NoPen and touch.navigating and state.out == []),
    (touch.pen == NoPen and touch.navigating) implies touch.path == [],
    (prev.pen == NoPen and prev.navigating) implies and {
      not(contactStroke),
      (touch.pen == NoPen and touch.down != Set()) implies touch.navigating
    }
  }
}
