module Binding {
  type Reservation = { owner: int, expires: int, attempt: int, active: bool }
  type Reply = { attempt: int, success: bool }
  var state: Reservation
  var submitted: Reservation
  var failed: bool
  var last: Reply
  // The current attempt's own reply arrived. Late replies for older attempts leave it alone.
  var replied: bool
  pure val none: Reply = { attempt: 0, success: false }

  pure val initial: Reservation = { owner: 1, expires: 300000, attempt: 0, active: false }
  action init = all { state' = initial, submitted' = initial, last' = none, failed' = false, replied' = false }

  pure def mayUse(b: Reservation, chat: int, now: int): bool =
    b.active and b.owner == chat and now < b.expires

  pure def offerReference(b: Reservation, chat: int, now: int, marker: int, readTool: bool): bool =
    mayUse(b, chat, now) and marker != 0 and marker == b.attempt and readTool

  pure def submit(b: Reservation, chat: int, now: int): Reservation =
    if (chat == b.owner and now < b.expires) { ...b, attempt: b.attempt + 1, active: true } else b

  pure def settle(b: Reservation, r: Reply): Reservation =
    if (not(r.success) and r.attempt == b.attempt) { ...b, active: false } else b

  // A fresh marker starts a new reply history. Only its own failure counts.
  action turn = all {
    state' = submit(state, 1, 0), submitted' = submit(state, 1, 0), last' = none, failed' = false,
    replied' = false
  }
  action reply(id: int, ok: bool): bool = all {
    last' = { attempt: id, success: ok },
    state' = settle(state, { attempt: id, success: ok }), submitted' = submitted,
    failed' = (failed or (id == submitted.attempt and not(ok))),
    replied' = (replied or id == state.attempt)
  }

  // Three turns. Any issued callback can repeat or arrive out of order.
  action step = any {
    all { state.attempt < 3, turn },
    all {
      state.attempt > 0,
      nondet id = 1.to(state.attempt).oneOf()
      nondet ok = Bool.oneOf()
      reply(id, ok)
    }
  }

  pure val times = Set(0, 299999, 300000)
  pure val chats = Set(1, 2)

  invariant referenceNeedsMatchingTurn = chats.forall(chat => times.forall(now =>
    0.to(3).forall(marker => Bool.forall(tool =>
      offerReference(state, chat, now, marker, tool) ==
        (state.active and chat == state.owner and now < state.expires and
          marker > 0 and marker == state.attempt and tool)))))

  invariant freshTurnRetiresReference = times.forall(now => now < state.expires implies
    times.forall(later => not(offerReference(submit(state, state.owner, now),
      state.owner, later, state.attempt, true))))

  invariant sameChatAndExpiry = chats.forall(caller => times.forall(now => {
    val sent = submit(state, caller, now)
    and {
      sent.owner == state.owner and sent.expires == state.expires,
      (caller != state.owner or now >= state.expires) implies sent == state,
      chats.forall(other => (other != state.owner or now >= state.expires) implies
        not(mayUse(settle(sent, last), other, now)))
    }
  }))

  invariant latestAttemptOwnsTools =
    state == { ...submitted, active: submitted.active and not(failed) }

  invariant earlierFailureCannotRevokeRetry =
    (submitted.attempt > 0 and not(failed)) implies
      times.forall(now => now < submitted.expires implies mayUse(state, submitted.owner, now))

  val pendingReply = state.active and not(replied)

  action settleCurrent = {
    nondet ok = Bool.oneOf()
    all { pendingReply, reply(state.attempt, ok) }
  }

  temporal pendingReplySettles =
    settleCurrent.weakFair(Set(replied)) implies
      always(pendingReply implies eventually(replied or not(state.active)))
}
