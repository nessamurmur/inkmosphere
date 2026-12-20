module History_test {
  import History.* from "./History"

  observation drew = accepted and last.kind == "Draw"
  observation erased = accepted and last.kind == "Erase"
  observation animated = accepted and last.kind == "Animate"
  observation animatedArrow = accepted and last.kind == "AnimateArrowRight"
  observation undidMotion = accepted and last.kind == "Undo"
  observation undidOlderMotion = undidMotion and last.arg != top(before.past)
  observation undidInk = accepted and last.kind == "UndoInk"
  observation redid = accepted and last.kind == "Redo"
  observation retried = retry and view.reply > 0
  observation idConflict = view.reply == conflict
  observation staleBase = view.reply == stale
  observation invalidChange = view.reply == invalid
  observation branched = accepted and isEdit(last) and before.future.length() > 0

  action send(kind: str, arg: int): bool = submit(fresh(paper, kind, arg))

  run twoUndosAndRedosTest = init
    .then(send("Draw", 2))
    .then(send("Draw", 1))
    .then(send("Erase", 1))
    .expect(paper.visible == Set(2))
    .then(send("UndoInk", 3))
    .expect(paper.visible == Set(1, 2))
    .then(send("UndoInk", 2))
    .expect(paper.visible == Set(1) and view.redo == 2)
    .then(send("Redo", 2))
    .expect(paper.visible == Set(1, 2) and view.redo == 3)
    .then(send("Redo", 3))
    .expect(paper.visible == Set(2) and view.revision == 7 and view.redo == 0)

  run matchingRevisionTest = init
    .then(send("Animate", 1)).expect(invalidChange)
    .then(send("Draw", 2))
    .then(send("Animate", 1)).expect(animated and view.animation == 2)
    .then(send("Undo", 1)).expect(invalidChange and view.animation == 2)
    .then(send("Undo", 2)).expect(undidMotion and view.animation == 0 and view.revision == 3)
    .then(send("Undo", 2)).expect(invalidChange and view.revision == 3)

  run olderMotionTest = init
    .then(send("Draw", 2))
    .then(send("AnimateArrowRight", 1))
    .then(send("Draw", 1))
    .then(send("Undo", 2))
    .expect(undidOlderMotion and paper.past == [1, 3] and view.animation == 0)
    .then(send("Redo", 2))
    .expect(view.animation == 2 and view.undo == 2 and paper.visible == Set(1, 3))

  run hiddenMotionTest = init
    .then(send("Draw", 2))
    .then(send("Animate", 1))
    .then(send("AnimateArrowRight", 1))
    .expect(invalidChange and view.animation == 2)
    .then(send("Erase", 1))
    .expect(view.animation == 0)
    .then(send("Undo", 2))
    .expect(invalidChange)
    .then(send("UndoInk", 3))
    .expect(view.animation == 2 and view.revision == 4)

  run retryAfterUndoTest = init
    .then(send("Draw", 2))
    .then(send("UndoInk", 1))
    .then(submit(fresh(blank, "Draw", 2)))
    .expect(retried and view.reply == 1 and view.revision == 2 and paper.visible == Set())
    .then(submit(fresh(blank, "Draw", 1)))
    .expect(idConflict and view.redo == 1)
    .then(send("Draw", 1))
    .expect(branched and view.redo == 0)
    .then(send("Redo", 1))
    .expect(invalidChange and paper.visible == Set(3))

  run invalidTargetsTest = init
    .then(send("Draw", 1))
    .then(send("Animate", 1))
    .expect(invalidChange)
    .then(send("Erase", 2))
    .expect(invalidChange)
    .then(send("Draw", 2))
    .then(send("UndoInk", 1))
    .expect(invalidChange and paper.visible == Set(1, 2))

  // Inject one fault into an otherwise normal walk.
  action bumpRetry = {
    nondet e = requests(paper).oneOf()
    val result = apply(paper, e)
    if (result.reply > 0 and result.page == paper)
      record(e, { ...result, page: { ...paper, revision: paper.revision + 1 } })
    else record(e, result)
  }

  action acceptStale = {
    nondet e = requests(paper).oneOf()
    val result = apply(paper, e)
    if (result.reply == stale)
      record(e, { page: accept(paper, e), reply: paper.revision + 1 })
    else record(e, result)
  }

  action keepRedo = {
    nondet e = requests(paper).oneOf()
    val result = apply(paper, e)
    if (isEdit(e))
      record(e, { ...result, page: { ...result.page, future: paper.future } })
    else record(e, result)
  }
}
