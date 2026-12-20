module Tablet_test {
  import Tablet.* from "./Tablet"

  observation entered = not(before.tablet.near) and pen.near and
    Set(ProximityIn(Stylus), ProximityIn(Eraser)).contains(last)
  observation hovered = last == Hover and before.tablet.near and
    pen.drag == Idle and pen.positioned
  observation started = last == TipDown(Stylus) and before.tablet.drag == Idle and pen.drag == Dot
  observation extended = last == TipMove and before.tablet.drag == Dot and pen.drag == Line
  observation drew = last == TipUp and state.out == [Stroke]
  observation erased = last == TipUp and state.out == [Erase]
  observation left = last == ProximityOut and before.tablet.near and not(pen.near)
  observation leftWithInk = left and state.out == [Stroke]
  observation leftSurface = last == SurfaceLeave and state.out == [Stroke] and not(pen.near)
  observation surfaceErase = last == SurfaceLeave and state.out == [Erase] and not(pen.near)
  observation cancelled = last == CancelDrag and inking(before.tablet.drag) and state.out == []
  observation lostFocus = last == FocusLost and inking(before.tablet.drag) and state.out == []

  observation touched = last == Begin(0) and prev.down == Set() and touch.path == [0]
  observation movedFinger = last == Move(0) and prev.path == [0] and touch.path == [0, 0]
  observation drewFinger = last == End(0) and state.out == [TouchStroke([0, 0, 0])]
  observation navigated = Set(Begin(0), Begin(1)).contains(last) and not(prev.navigating) and
    touch.navigating and touch.down == Set(0, 1) and touch.pen == NoPen
  observation pinched = state.out == [Pinch]
  observation displacedFinger = last == BeginPen(Stylus) and prev.path == [0] and
    touch.path == [penId]
  observation drewPen = last == End(penId) and state.out == [TouchStroke([penId, penId, penId])]
  observation erasedContact = last == End(penId) and state.out == [Erase]
  observation lifted = prev.navigating and prev.pen == NoPen and Set(End(0), End(1)).contains(last)
    and touch == empty and state.out == []
  observation interrupted = last == CancelContacts and prev.path != [] and touch == empty

  // core/tests/interaction.rs, a_stylus_displaces_accidental_fingers_and_only_commits_its_own_path
  run stylusDisplacesFingersTest = init
    .then(send(Begin(0)))
    .then(send(BeginPen(Stylus)))
    .expect(displacedFinger)
    .then(send(Begin(1)))
    .then(send(Move(0)))
    .expect(state.out == [] and touch.path == [penId])
    .then(send(Move(penId)))
    .expect(state.out == [] and touch.path == [penId, penId])
    .then(send(End(1)))
    .expect(state.out == [])
    .then(send(End(penId)))
    .expect(drewPen)
    .then(send(End(0)))
    .expect(state.out == [] and touch == empty)

  // interrupted_contacts_cannot_create_a_stroke_on_lift
  action interrupt(id: int): bool = init
    .then(send(if (id == penId) BeginPen(Stylus) else Begin(id)))
    .then(send(CancelContacts))
    .expect(interrupted and state.out == [])
    .then(send(Move(id)))
    .expect(state.out == [])
    .then(send(End(id)))
    .expect(state.out == [] and touch == empty)

  run interruptFingerTest = interrupt(0)
  run interruptStylusTest = interrupt(penId)

  // a_pinch_anchors_the_ink_and_lifting_either_finger_cannot_send
  action pinch(first: int): bool = init
    .then(send(Begin(0)))
    .then(send(Begin(1)))
    .expect(navigated and touch.path == [])
    .then(send(Move(1)))
    .expect(pinched)
    .then(send(End(first)))
    .expect(state.out == [] and touch.navigating)
    .then(send(Move(1 - first)))
    .expect(state.out == [] and touch.path == [])
    .then(send(End(1 - first)))
    .expect(state.out == [] and touch == empty)

  run firstLiftsTest = pinch(0)
  run secondLiftsTest = pinch(1)

  run fingerStrokeTest = init
    .then(send(Begin(0)))
    .then(send(Move(0)))
    .then(send(End(0)))
    .expect(drewFinger and touch == empty)

  run contactEraserTest = init
    .then(send(BeginPen(Eraser)))
    .then(send(Move(penId)))
    .expect(touch.path == [] and state.out == [])
    .then(send(End(penId)))
    .expect(erasedContact and touch == empty)

  run strokeTest = init
    .then(send(ProximityIn(Stylus)))
    .then(send(Hover))
    .expect(hovered and state.out == [])
    .then(send(TipDown(Stylus)))
    .then(send(TipMove))
    .expect(extended)
    .then(send(TipUp))
    .expect(drew)
    .then(send(ProximityOut))
    .expect(left and commits == 1 and state.out == [])

  run rawLeaveTest = init
    .then(send(TipDown(Stylus)))
    .then(send(ProximityOut))
    .expect(leftWithInk and leaveClearsPending)
    .then(send(TipUp))
    .expect(state.out == [] and commits == 1)

  run surfaceLeaveTest = init
    .then(send(TipDown(Stylus)))
    .then(send(SurfaceLeave))
    .expect(leftSurface and commits == 1 and leaveClearsPending)
    .then(send(TipDown(Eraser)))
    .then(send(SurfaceLeave))
    .expect(state.out == [Erase] and leaveClearsPending)
    .then(send(TipDown(Eraser)))
    .then(send(ProximityOut))
    .expect(state.out == [] and leaveClearsPending)

  run duplicateDownTest = init
    .then(send(TipDown(Stylus)))
    .then(send(TipDown(Eraser)))
    .then(send(TipUp))
    .expect(drew and pen.tool == Eraser)
    .then(send(TipUp))
    .expect(state.out == [] and commits == 1)

  run cancelTest = init
    .then(send(TipDown(Stylus)))
    .then(send(CancelDrag))
    .expect(cancelled and pen.near and pen.positioned)
    .then(send(TipMove))
    .then(send(TipUp))
    .expect(state.out == [] and commits == 0)
    .then(send(TipDown(Stylus)))
    .then(send(FocusLost))
    .expect(lostFocus and leaveClearsPending)
    .then(send(SurfaceLeave))
    .expect(state.out == [] and commits == 0)

  action commitOnCancel = {
    nondet e = events.oneOf()
    val result = apply(current, e)
    if (e == CancelDrag and inking(pen.drag)) record(e, { ...result, out: [Stroke] })
    else record(e, result)
  }

  action eraserInks = {
    nondet e = events.oneOf()
    val result = apply(current, e)
    if (e == TipUp and pen.drag == Erasing) record(e, { ...result, out: [Stroke] })
    else record(e, result)
  }
}
