module Answer {
  type Player = { latest: int, active: int, audible: bool, starts: int }

  var state: Player
  var before: Player
  var last: int
  var callback: int

  pure val initial: Player = { latest: 0, active: 0, audible: false, starts: 0 }
  action init = all { state' = initial, before' = initial, last' = 1, callback' = 0 }

  pure def silence(p: Player): Player = { ...p, active: 0, audible: false }

  // Listen toggles playback (0), stop cancels it (1). Each ready (2) or
  // finished (3) callback names one playback, even on a replay of the same answer.
  pure def hearStep(p: Player, event: int, job: int): Player =
    if (event == 0)
      if (p.active > 0) silence(p)
      else { ...p, latest: p.latest + 1, active: p.latest + 1, audible: false }
    else if (event == 1) silence(p)
    else if (job == 0 or p.active != job) p
    else if (event == 2 and not(p.audible)) { ...p, audible: true, starts: p.starts + 1 }
    else if (event == 3) silence(p)
    else p

  action send(event: int, job: int): bool = all {
    before' = state, last' = event, callback' = job, state' = hearStep(state, event, job)
  }

  action step = {
    nondet event = (if (state.latest == 4 and state.active == 0) Set(1, 2, 3) else 0.to(3)).oneOf()
    nondet job = 0.to(if (event < 2) 0 else state.latest).oneOf()
    send(event, job)
  }

  invariant playbackValid = state.latest >= before.latest and state.active <= state.latest
    and (state.audible implies state.active > 0)

  invariant onlyTheActiveAnswer = and {
    state.starts <= before.starts + 1,
    state.starts > before.starts implies
      (last == 2 and callback > 0 and before.active == callback and not(before.audible))
  }

  invariant stopStaysSilent = {
    val stopped = silence(state)
    val late = hearStep(stopped, 2, callback)
    val replay = hearStep(stopped, 0, 0)
    and {
      last == 1 implies state == silence(before),
      not(late.audible) and late.starts == state.starts,
      not(hearStep(replay, 2, state.latest).audible)
    }
  }

  invariant listenAgainStops = (last == 0 and before.active > 0) implies state == silence(before)

  invariant oldPlaybackCannotInterrupt =
    (last >= 2 and callback != before.active) implies state == before

  action finishActive = all {
    state.active > 0,
    send(3, state.active)
  }

  temporal playbackSettles =
    finishActive.weakFair(Set(state)) implies
      always(state.active > 0 implies eventually(state.active == 0))
}
