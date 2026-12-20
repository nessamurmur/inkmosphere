module Mark {
  type CheckTrace = { right: int, bottom: int, turned: bool, valid: bool, left: bool }
  var state: CheckTrace
  var point: (int, int)
  pure val beginCheck: CheckTrace = { right: 0, bottom: 0, turned: false, valid: true, left: true }
  action init = all { state' = beginCheck, point' = (0, 0) }

  pure def bend(x: int, y: int): bool =
    36 <= x and x <= 96 and 40 <= y and y <= 96 and -28 <= x-y and x-y <= 28

  pure def traceCheck(p: CheckTrace, x: int, y: int): CheckTrace = {
    right: if (x > p.right) x else p.right,
    bottom: if (y > p.bottom) y else p.bottom,
    turned: p.turned or bend(x, y),
    valid: p.valid and p.right <= x+16 and y <= 104 and
      (p.turned or (x <= 96 and p.bottom <= y+16)),
    left: p.left and x <= 12 and -32 <= y and y <= 32
  }

  // Each contact returns 1 for Keep, 2 for discard, or 0 for neither.
  pure def endCheck(p: CheckTrace, x: int, y: int): int = {
    val result = traceCheck(p, x, y)
    if (result.valid and result.turned and 152 <= x and y <= -48) 1
    else if (result.left and x <= -96) 2 else 0
  }

  pure def reviewMark(startId: int, current: int, uninterrupted: bool, elapsed: int,
                      first: List[int], last: List[int]): int =
    if (startId > 0 and current == startId and uninterrupted and elapsed < 1800 and
        Set(1, 3).contains(first.length()) and first == last and
        first.indices().forall(i => first.nth(i) == first.head())) first.head() else 0

  // Keep the prefix and the latest point so every sample can also be a release.
  val after = traceCheck(state, point._1, point._2)
  val decision = endCheck(state, point._1, point._2)
  action move(x: int, y: int): bool = all { state' = after, point' = (x, y) }
  action step = any {
    all { state' = beginCheck, point' = (0, 0) },
    move(50, 60), move(99, 0), move(0, 105), move(-96, 32),
    move(151, -48), move(152, -47), move(152, -48)
  }

  invariant onlyABendArmsTheCheck = and {
    not(beginCheck.turned),
    (not(state.turned) and after.turned) implies bend(point._1, point._2),
    not(state.valid) implies not(after.valid),
    decision == 1 implies (state.turned and state.valid and point._1 >= 152 and point._2 <= -48),
    decision == 2 implies (point._1 <= -96 and -32 <= point._2 and point._2 <= 32),
    endCheck(beginCheck, point._1, point._2) != 1
  }

  // A replacement at the same revision has a different rendered ID.
  val groups = Set([decision], [decision, decision], [decision, decision, decision], [1, decision, 1])
  invariant noAccidentalApproval =
    groups.forall(first => Set(first, [0], [1, 0, 1]).forall(last =>
      Set((7, 7), (7, 8), (0, 0)).forall(ids => Bool.forall(live => Set(1799, 1800).forall(t =>
        reviewMark(ids._1, ids._2, live, t, first, last) == 1 implies and {
          ids._1 > 0 and ids._1 == ids._2 and t < 1800 and live,
          first == last, first == [1] or first == [1, 1, 1]
        })))))
}
