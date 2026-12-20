module Binding_test {
  import Binding.* from "./Binding"

  observation offered = offerReference(state, 1, 299999, state.attempt, true)
  observation retired = offered and state.attempt > 1 and
    not(offerReference(state, 1, 0, state.attempt - 1, true))
  observation confirmed = offered and last.success and last.attempt == state.attempt
  observation ignoredFailure = offered and last != none and not(last.success) and last.attempt < state.attempt
  observation awaitingAfterLateReply = pendingReply and last != none
  observation revoked = failed and not(state.active)
  observation stayedRevoked = revoked and last.success

  run lateFailureTest = init
    .then(turn).expect(offered)
    .then(turn).expect(retired)
    .then(reply(2, true)).expect(confirmed)
    .then(reply(1, false)).expect(ignoredFailure and not(pendingReply))
    .then(reply(2, false)).expect(revoked)
    .then(reply(1, true)).expect(stayedRevoked)
    .then(turn).expect(offered and state.attempt == 3)

  run refusedTest = init.then(turn).expect(and {
    not(offerReference(state, 2, 0, 1, true)),
    not(offerReference(state, 1, 0, 0, true)),
    not(offerReference(state, 1, 0, 1, false)),
    not(offerReference(state, 1, 300000, 1, true)),
    submit(state, 2, 0) == state,
    submit(state, 1, 300000) == state
  }).then(reply(1, false)).expect(not(offerReference(state, 1, 0, 1, true)))
}
