module Review_test {
  import Review.* from "./Review"

  observation previewed = before.draft == None and state.draft != None and state.page == before.page
  observation discarded = before.draft != None and state.draft == None and state.page == before.page
  observation retargeted = stale and state.target != before.target
  observation edited = stale and state.page.revision > before.page.revision
  observation keptMotion = before.page.effect == Still and state.page.effect != Still
  observation undone = before.page.effect != Still and state.page.effect == Still

  run keepAndUndoTest = init
    .then(move(receive(state, arrow)))
    .expect(previewed)
    .then(move(decide(state, true)))
    .expect(keptMotion and state.page.effect == Motion({ stroke: 1, arrow: true, keptAt: 3 }))
    .then(move(receive(state, arrow)))
    .expect(state == before)
    .then(move({ ...state, page: undo(state.page) }))
    .expect(undone and state.page == { ...page, revision: 4 })

  run discardTest = init
    .then(move(receive(state, { ...arrow, kind: Reveal })))
    .expect(previewed)
    .then(move(receive(state, { ...arrow, kind: Unsupported })))
    .expect(state == before)
    .then(move(decide(state, false)))
    .expect(discarded and state == initial)

  run changedRevisionTest = init
    .then(move(receive(state, arrow)))
    .then(edit)
    .expect(edited)
    .then(move(decide(state, true)))
    .expect(discarded)

  run changedTargetTest = init
    .then(move(receive(state, arrow)))
    .then(move({ ...state, target: 2 }))
    .expect(retargeted)
    .then(move(decide(state, true)))
    .expect(discarded)
}
