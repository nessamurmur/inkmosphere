module Mark_test {
  import Mark.* from "./Mark"

  observation bent = not(state.turned) and after.turned and after.valid
  observation extended = state.turned and point == (99, 0) and after.valid
  observation invalidated = state.valid and point == (0, 105) and not(after.valid)
  observation tooShort = state.turned and state.valid and point == (151, -48) and decision == 0
  observation tooLow = state.turned and state.valid and point == (152, -47) and decision == 0
  observation approved = decision == 1 and reviewMark(7, 7, true, 1799, [decision], [decision]) == 1
  observation discarded = decision == 2
  observation replaced = decision == 1 and reviewMark(7, 8, true, 1100, [decision], [decision]) == 0

  run canReviewTheSameMarkTest = init
    .then(move(50, 60)).expect(bent)
    .then(move(166, -62))
    .expect(and {
      decision == 1,
      reviewMark(7, 7, true, 1100, [1, 1, 1], [1, 1, 1]) == 1,
      reviewMark(7, 7, true, 1100, [2], [2]) == 2,
      replaced
    })

  run distinctFinishTest = init
    .then(move(50, 60)).then(move(99, 0)).expect(extended)
    .then(move(151, -48)).expect(tooShort)
    .then(move(152, -47)).expect(tooLow)
    .then(move(152, -48)).expect(approved)

  run cannotRecoverTest = init
    .then(move(0, 105)).expect(invalidated)
    .then(move(50, 60)).then(move(166, -62)).expect(decision == 0)

  run releaseTest = init.then(move(-96, 32)).expect(and {
    discarded,
    reviewMark(7, 7, false, 1100, [1], [1]) == 0,
    reviewMark(7, 7, true, 1800, [1], [1]) == 0,
    reviewMark(7, 7, true, 1100, [1, 1, 1], [1, 0, 1]) == 0,
    reviewMark(7, 7, true, 1100, [1, 2, 1], [1, 2, 1]) == 0
  })
}
