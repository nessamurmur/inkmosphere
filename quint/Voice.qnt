module Voice {
  type Phase = Idle | Recording | Decoding | ForChat
  type Input = Start | Stop | ReleaseToChat | Cancel | Blur | ChangeScope | Share
    | Complete({ job: int, success: bool })
  type Voice = { phase: Phase, ticket: int, note: int, sends: int }
  // Stopping a capture owes exactly one result for its ticket.
  type Callback = Delivered | Owed(bool)

  var state: Voice
  var before: Voice
  var last: Input
  var callback: Callback

  pure val initial: Voice = { phase: Idle, ticket: 0, note: 0, sends: 0 }
  action init = all { state' = initial, before' = initial, last' = Stop, callback' = Delivered }

  pure def listen(s: Voice, input: Input): Voice = {
    val stopped = { ...s, phase: Idle, ticket: s.ticket + 1 }
    match input {
      | Start => if (s.phase == Idle) { ...stopped, phase: Recording, note: 0 } else s
      | Stop => if (s.phase == Recording) { ...s, phase: Decoding } else s
      | ReleaseToChat => if (s.phase == Recording) { ...s, phase: ForChat } else s
      | Cancel => stopped
      | Blur => stopped
      | ChangeScope => { ...stopped, note: 0 }
      | Share => if (s.phase == Idle) { ...s, sends: s.sends + 1 } else s
      | Complete(r) =>
          if ((s.phase == Decoding or s.phase == ForChat) and s.ticket == r.job)
            { ...s, phase: Idle, note: if (r.success) r.job else 0,
              sends: s.sends + (if (s.phase == ForChat and r.success) 1 else 0) }
          else s
    }
  }

  action send(input: Input): bool = all {
    before' = state, last' = input, state' = listen(state, input),
    nondet success = Bool.oneOf()
    callback' =
      if (state.phase == Recording and Set(Stop, ReleaseToChat).contains(input)) Owed(success)
      else match input { | Complete(r) => if (r.job == state.ticket) Delivered else callback | _ => callback }
  }

  // Up to four tickets. Old callbacks can still arrive after the last capture.
  action step = {
    nondet job = 0.to(state.ticket).oneOf()
    nondet success = Set(true, false).oneOf()
    nondet input = Set(Stop, ReleaseToChat, Complete({ job: job, success: success }))
      .union(if (state.ticket < 4) Set(Start, Cancel, Blur, ChangeScope) else Set())
      .union(if (state.sends < 3) Set(Share) else Set()).oneOf()
    send(input)
  }

  val authorized = (last == Share and before.phase == Idle) or
    (before.phase == ForChat and last == Complete({ job: before.ticket, success: true }))

  invariant preservesVoice = and {
    state.note <= state.ticket,
    state.phase != Idle implies (state.note == 0 and state.ticket > 0),
    state.ticket >= before.ticket,
    state.sends == before.sends + (if (authorized) 1 else 0),
    (before.phase != Idle and last == Share) implies state == before,
    last == ChangeScope implies state.note == 0
  }

  // Inductive across any suffix without Share or ReleaseToChat.
  invariant noImplicitSharing =
    (before.phase != ForChat and last != Share and last != ReleaseToChat) implies
      (state.phase != ForChat and state.sends == before.sends)

  invariant onlyDeliberateReleaseCanArm = and {
    (before.phase != ForChat and state.phase == ForChat) implies
      (before.phase == Recording and last == ReleaseToChat),
    last == Stop implies state.sends == before.sends,
    state.phase == Recording implies listen(state, Stop).phase != ForChat
  }

  invariant completedTalkIsSingleUse = match last {
    | Complete(r) => listen(state, last) == state and
        (state.sends > before.sends implies (authorized and state.sends == before.sends + 1 and state.note == r.job))
    | _ => true
  }

  // Tickets never decrease. Interrupting a capture makes its callback old forever.
  invariant oldResultIgnored = match last {
    | Complete(r) => r.job < before.ticket implies state == before
    | _ => true
  }

  invariant cancellationInvalidatesCapture =
    (before.phase != Idle and Set(Cancel, Blur, ChangeScope).contains(last)) implies
      (state.phase == Idle and state.note == 0 and state.ticket > before.ticket)

  val pendingCallback = state.phase == Decoding or state.phase == ForChat

  action deliverComplete = {
    nondet success = Bool.oneOf()
    all { pendingCallback, callback == Owed(success), send(Complete({ job: state.ticket, success: success })) }
  }

  temporal pendingCallbackSettles =
    deliverComplete.weakFair((state, callback)) implies
      always(pendingCallback implies eventually(state.phase == Idle))
}
