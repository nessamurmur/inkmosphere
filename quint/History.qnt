module History {
  // arg is a draw shape (0 empty, 1 dot, 2 horizontal), stroke ID or edit revision.
  type Event = { id: int, base: int, kind: str, arg: int }
  type Paper = {
    events: List[Event], revision: int, visible: Set[int],
    past: List[int], future: List[int]
  }
  type View = {
    revision: int, strokes: Set[{ id: int, shape: int }],
    animation: int, target: int, motion: str,
    undo: int, undoKind: str, redo: int, reply: int
  }

  var paper: Paper
  var before: Paper
  var last: Event
  var view: View

  pure val blank: Paper = { events: [], revision: 0, visible: Set(), past: [], future: [] }
  pure val none: Event = { id: 0, base: 0, kind: "", arg: 0 }
  pure val conflict = -1
  pure val stale = -2
  pure val invalid = -3

  pure def fresh(p: Paper, kind: str, arg: int): Event =
    { id: p.revision + 1, base: p.revision, kind: kind, arg: arg }

  // Revision zero represents a missing edit, including an empty stack.
  pure def top(stack: List[int]): int =
    if (stack.length() == 0) 0 else stack.nth(stack.length() - 1)

  pure def edit(p: Paper, r: int): Event =
    if (r == 0) none else p.events.nth(r - 1)

  pure def isMotion(e: Event): bool =
    e.kind == "Animate" or e.kind == "AnimateArrowRight"

  pure def live(p: Paper): List[int] =
    p.past.select(r => isMotion(edit(p, r)) and p.visible.contains(edit(p, r).arg))

  pure def observe(p: Paper, reply: int): View = {
    val animation = top(live(p))
    val undo = top(p.past)
    {
      revision: p.revision,
      strokes: p.visible.map(r => { id: r, shape: edit(p, r).arg }),
      animation: animation, target: edit(p, animation).arg, motion: edit(p, animation).kind,
      undo: undo, redo: top(p.future),
      undoKind: if (undo == 0) "" else if (isMotion(edit(p, undo))) "Undo" else "UndoInk",
      reply: reply
    }
  }

  action init = all {
    paper' = blank, before' = blank, last' = none, view' = observe(blank, 0)
  }

  pure def valid(p: Paper, e: Event): bool = {
    val r = e.arg
    if (e.kind == "Draw") r == 1 or r == 2
    else if (e.kind == "Erase") p.visible.contains(r)
    else if (isMotion(e))
      p.visible.contains(r) and edit(p, r).arg == 2 and live(p).length() == 0
    else if (e.kind == "Undo") r != 0 and r == top(live(p))
    else if (e.kind == "UndoInk")
      r != 0 and r == top(p.past) and not(isMotion(edit(p, r)))
    else e.kind == "Redo" and r != 0 and r == top(p.future)
  }

  pure def isUndo(e: Event): bool = e.kind == "Undo" or e.kind == "UndoInk"
  pure def isEdit(e: Event): bool = e.kind == "Draw" or e.kind == "Erase" or isMotion(e)

  pure def project(p: Paper, r: int, forward: bool): Set[int] = {
    val e = edit(p, r)
    val stroke = if (e.kind == "Draw") r else e.arg
    if (isMotion(e)) p.visible
    else if ((e.kind == "Draw") == forward) p.visible.union(Set(stroke))
    else p.visible.exclude(Set(stroke))
  }

  pure def accept(p: Paper, e: Event): Paper = {
    val r = p.revision + 1
    val logged = { ...p, events: p.events.append(e), revision: r }
    if (isUndo(e)) {
      // A legacy motion can sit below newer ink.
      { ...logged, visible: project(p, e.arg, false),
        past: p.past.select(i => i != e.arg), future: p.future.append(e.arg) }
    } else if (e.kind == "Redo") {
      { ...logged, visible: project(p, e.arg, true),
        past: p.past.append(e.arg), future: p.future.slice(0, p.future.length() - 1) }
    } else {
      { ...logged, visible: project(logged, r, true), past: p.past.append(r), future: [] }
    }
  }

  type Result = { page: Paper, reply: int }
  pure def apply(p: Paper, e: Event): Result = {
    val known = p.events.select(old => old.id == e.id)
    if (known.length() > 0) {
      val old = known.head()
      { page: p, reply: if (old == e) old.base + 1 else conflict }
    } else if (e.base != p.revision) { page: p, reply: stale }
    else if (e.id == 0 or not(valid(p, e))) { page: p, reply: invalid }
    else { page: accept(p, e), reply: p.revision + 1 }
  }

  action record(e: Event, result: Result): bool = all {
    before' = paper, last' = e, paper' = result.page, view' = observe(result.page, result.reply)
  }

  action submit(e: Event): bool = record(e, apply(paper, e))

  // Canonical fresh IDs remove permutations of names. Reuse any accepted ID.
  pure def requests(p: Paper): Set[Event] = {
    val draw = fresh(p, "Draw", 2)
    val old = p.events.indices().map(i => p.events.nth(i))
    // Also reuse the first draw's ID and base with a different shape.
    val changed = if (p.revision == 0) Set()
      else Set({ ...p.events.head(), arg: if (p.events.head().arg == 1) 2 else 1 })
    val targets = if (p.visible == Set()) Set(1) else p.visible
    Set(draw, fresh(p, "Draw", 1), fresh(p, "Draw", 0),
        { ...draw, id: 0 }, { ...draw, base: if (p.revision == 0) 1 else p.revision - 1 },
        fresh(p, "Undo", top(live(p))), fresh(p, "UndoInk", top(p.past)),
        fresh(p, "Redo", top(p.future)))
      .union(targets.map(r => fresh(p, "Erase", r)))
      .union(targets.map(r => fresh(p, "Animate", r)))
      .union(targets.map(r => fresh(p, "AnimateArrowRight", r)))
      .union(old).union(changed)
      .union(old.map(e => { ...e, base: p.revision }))
  }

  action sample = {
    nondet request = requests(paper).oneOf()
    submit(request)
  }

  // After five accepted events TLC can still explore retries and conflicts.
  action step = {
    nondet request = requests(paper).oneOf()
    all {
      paper.revision < 5 or request.id <= paper.revision,
      submit(request)
    }
  }

  val accepted = paper.revision > before.revision
  val previous = before.events.select(e => e.id == last.id)
  val retry = previous.length() > 0 and previous.head() == last

  invariant revisionMatches = and {
    paper.revision == paper.events.length(),
    accepted implies and {
      paper.revision == before.revision + 1,
      paper.events == before.events.append(last),
      view.reply == paper.revision
    }
  }

  invariant retryUnchanged = retry implies
    (paper == before and view.reply == previous.head().base + 1)

  invariant rejectedUnchanged = and {
    (previous.length() > 0 and not(retry)) implies view.reply == conflict,
    (previous.length() == 0 and last.base != before.revision) implies view.reply == stale,
    (last != none and previous.length() == 0 and last.base == before.revision) implies
      (if (last.id == 0 or not(valid(before, last))) view.reply == invalid else accepted),
    view.reply < 0 implies paper == before
  }

  invariant editClearsRedo = (accepted and isEdit(last)) implies paper.future == []

  // Check the actual redo transition from every undo, even at the search bound.
  invariant undoRedoRestoresInk = (accepted and isUndo(last)) implies {
    val redo = apply(paper, fresh(paper, "Redo", last.arg))
    and {
      top(paper.future) == last.arg,
      redo.reply == paper.revision + 1,
      redo.page.visible == before.visible
    }
  }

  invariant replayMatches =
    paper.events.foldl(blank, (p, e) => apply(p, e).page) == paper

  invariant oneAnimation = live(paper).length() <= 1

  // Once a stroke is validated, Keep depends only on visibility and a still page.
  // Exercise both effects even on shapes the public request guard would reject.
  invariant undoRestoresInk = view.animation == 0 implies
    paper.visible.forall(id => Set("Animate", "AnimateArrowRight").forall(kind => {
      val kept = accept(paper, fresh(paper, kind, id))
      val r = paper.revision + 1
      val shown = observe(kept, r)
      val undone = apply(kept, fresh(kept, "Undo", r))
      and {
        shown.revision == r, shown.animation == r, shown.motion == kind, shown.target == id,
        shown.strokes == view.strokes,
        undone.reply == r + 1, undone.page.revision == r + 1,
        live(undone.page) == [], observe(undone.page, undone.reply).strokes == view.strokes
      }
    }))

  invariant keepAndUndo = and {
    (accepted and isMotion(last)) implies {
      val undone = apply(paper, fresh(paper, "Undo", view.animation))
      and {
        live(before) == [], before.visible.contains(last.arg),
        before.visible == paper.visible,
        view.animation == before.revision + 1,
        view.target == last.arg, view.motion == last.kind,
        undone.reply == before.revision + 2,
        undone.page.visible == before.visible,
        live(undone.page) == live(before)
      }
    },
    (accepted and last.kind == "Undo") implies and {
      last.arg != 0, last.arg == top(live(before)),
      before.visible == paper.visible, view.animation == 0,
      paper.past == before.past.select(r => r != last.arg),
      paper.revision == before.revision + 1
    }
  }
}
