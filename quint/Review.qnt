module Review {
  type Stroke = { id: int, points: List[(int, int)] }
  type Playback = Still | Motion({ stroke: int, arrow: bool, keptAt: int })
  type Page = { ink: List[Stroke], effect: Playback, revision: int }
  type Kind = ArrowRight | Reveal | Unclear | Unsupported
  type Offer = { revision: int, stroke: int, kind: Kind }
  type Draft = None | Preview(Offer)
  type State = { page: Page, target: int, draft: Draft }

  var state: State
  var before: State
  pure val page: Page = { ink: [{ id: 1, points: [(0, 0), (1, 1)] },
    { id: 2, points: [(0, 0), (2, 2)] }], effect: Still, revision: 2 }
  pure val initial: State = { page: page, target: 1, draft: None }
  action init = all { state' = initial, before' = initial }
  action move(s: State): bool = all { state' = s, before' = state }

  pure def allowed(s: State, o: Offer): bool =
    o.revision == s.page.revision and o.stroke == s.target and Set(Reveal, ArrowRight).contains(o.kind)
  pure def eligible(s: State, o: Offer): bool = s.page.effect == Still and
    s.page.ink.indices().exists(i => s.page.ink.nth(i).id == s.target) and allowed(s, o)
  pure def receive(s: State, o: Offer): State =
    if (eligible(s, o)) { ...s, draft: Preview(o) } else s
  pure def decide(s: State, approve: bool): State = {
    val clear = { ...s, draft: None }
    match s.draft {
      | None => clear
      | Preview(o) => {
          val r = s.page.revision + 1
          val motion = Motion({ stroke: s.target, arrow: o.kind == ArrowRight, keptAt: r })
          if (approve and eligible(s, o)) { ...clear, page: { ...s.page, effect: motion, revision: r } }
          else clear
        }
    }
  }
  pure def undo(p: Page): Page = { ...p, effect: Still, revision: p.revision + 1 }

  // Offers refer to one snapshot. Selection or revision may change before Keep.
  pure val arrow: Offer = { revision: 2, stroke: 1, kind: ArrowRight }
  pure val offers = Set(arrow, { ...arrow, kind: Reveal }, { ...arrow, stroke: 2 },
    { ...arrow, kind: Unclear }, { ...arrow, kind: Unsupported }, { ...arrow, revision: 1 })
  action edit = all { state.page == page, move({ ...state, page: { ...page, revision: 3 } }) }
  action step = any {
    { nondet o = offers.oneOf() move(receive(state, o)) },
    { nondet id = 1.to(3).oneOf() move({ ...state, target: id }) },
    move(decide(state, true)), move(decide(state, false)), edit,
    all { state.page.effect != Still, move({ ...state, page: undo(state.page) }) }
  }

  invariant noProposalWrites = offers.forall(o => {
    val shown = receive(state, o)
    and {
      shown.page == state.page, decide(shown, false).page == state.page,
      not(allowed(state, o)) implies (shown == state and
        (state.draft == None implies decide(shown, true) == state))
    }
  })
  val stale = match state.draft {
    | None => false
    | Preview(o) => o.revision != state.page.revision or o.stroke != state.target
  }
  invariant stalePreviewCannotCommit = stale implies decide(state, true).page == state.page
  invariant oneKeptMotion = offers.filter(o => eligible(state, o)).forall(o => {
    val shown = receive(state, o)
    val kept = decide(shown, true)
    val r = state.page.revision + 1
    and {
      shown.draft == Preview(o), kept.page.ink == state.page.ink, kept.page.revision == r,
      kept.page.effect == Motion({ stroke: state.target, arrow: o.kind == ArrowRight, keptAt: r }),
      decide(receive(kept, o), true) == kept, undo(kept.page) == { ...state.page, revision: r + 1 }
    }
  })
}
