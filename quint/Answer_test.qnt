module Answer_test {
  import Answer.* from "./Answer"

  observation requested = state.latest > before.latest and state.active == state.latest
  observation cancelled = last == 1 and before.active > 0 and state.active == 0
  observation sounded = not(before.audible) and state.audible
  observation stopped = last == 0 and before.audible and state.active == 0
  observation ended = last == 3 and before.audible and state.active == 0
  observation lateReady = last == 2 and callback > 0 and before.active == 0 and not(state.audible)
  observation lateEnd = last == 3 and callback > 0 and callback != before.active and state.audible

  run cancelReplayTest = init
    .then(send(0, 0)).expect(requested)
    .then(send(1, 0)).expect(cancelled)
    .then(send(2, 1)).expect(lateReady and state.starts == 0)
    .then(send(0, 0)).expect(requested)
    .then(send(2, 1)).expect(state == before)
    .then(send(2, 2)).expect(sounded)
    .then(send(2, 2)).expect(state == before and state.starts == 1)
    .then(send(3, 1)).expect(lateEnd)
    .then(send(3, 2)).expect(ended)

  run toggleTest = init
    .then(send(0, 0))
    .then(send(0, 0)).expect(state.active == 0)
    .then(send(2, 1)).expect(lateReady)
    .then(send(0, 0))
    .then(send(2, 2)).expect(sounded)
    .then(send(0, 0)).expect(stopped and not(state.audible))
}
