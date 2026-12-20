module Crop {
  type Point = (int, int)
  type Segment = { a: Point, b: Point }
  type Box = { left: int, top: int, right: int, bottom: int }
  type Interval = { lo: int, hi: int }
  var line: Segment
  var box: Box

  action init = {
    nondet ax = (-1).to(3).oneOf()
    nondet ay = (-1).to(3).oneOf()
    nondet bx = (-1).to(3).oneOf()
    nondet by = (-1).to(3).oneOf()
    nondet bounds = Set({ left: 0, top: 0, right: 2, bottom: 2 },
      { left: -1, top: 1, right: 1, bottom: 2 }).oneOf()
    all { line' = { a: (ax, ay), b: (bx, by) }, box' = bounds }
  }
  pure def reverse(s: Segment): Segment = { a: s.b, b: s.a }
  action step = all { line' = reverse(line), box' = box }

  // Every boundary crossing falls on a tick. Doubling also gives a tick
  // strictly between any two distinct crossings, even on opposite axes.
  pure def span(a: int, b: int): int = if (a == b) 1 else if (a < b) b-a else a-b
  pure def ticks(s: Segment): int = 2 * span(s.a._1, s.b._1) * span(s.a._2, s.b._2)

  pure def axis(a: int, b: int, lo: int, hi: int, d: int): Interval = {
    val unit = d / span(a, b)
    if (a < b) { lo: (lo-a)*unit, hi: (hi-a)*unit }
    else if (a > b) { lo: (a-hi)*unit, hi: (a-lo)*unit }
    else if (lo <= a and a <= hi) { lo: 0, hi: d }
    else { lo: d, hi: 0 }
  }
  pure def both(i: Interval, j: Interval): Interval =
    { lo: if (i.lo > j.lo) i.lo else j.lo, hi: if (i.hi < j.hi) i.hi else j.hi }
  pure def visibleRange(s: Segment, b: Box): Interval = {
    val d = ticks(s)
    both({ lo: 0, hi: d }, both(axis(s.a._1, s.b._1, b.left, b.right, d),
      axis(s.a._2, s.b._2, b.top, b.bottom, d)))
  }

  pure def scaled(s: Segment, b: Box, t: int): Point = {
    val d = ticks(s)
    ((s.a._1 - b.left)*d + (s.b._1 - s.a._1)*t,
     (s.a._2 - b.top)*d + (s.b._2 - s.a._2)*t)
  }
  pure def roundHalfUp(n: int, d: int): int =
    if (n >= 0) (2*n + d) / (2*d) else -((d - 2*n - 1) / (2*d))
  pure def localPoint(s: Segment, b: Box, t: int): Point = {
    val p = scaled(s, b, t)
    (roundHalfUp(p._1, ticks(s)), roundHalfUp(p._2, ticks(s)))
  }
  pure def clip(s: Segment, b: Box): List[Point] = {
    val i = visibleRange(s, b)
    if (i.lo > i.hi) [] else [localPoint(s, b, i.lo), localPoint(s, b, i.hi)]
  }

  val d = ticks(line)
  val interval = visibleRange(line, box)
  val piece = clip(line, box)

  pure def includes(i: Interval, t: int): bool = i.lo <= t and t <= i.hi
  pure def bounded(p: Point, b: Box, scale: int): bool =
    0 <= p._1 and p._1 <= (b.right-b.left)*scale and
    0 <= p._2 and p._2 <= (b.bottom-b.top)*scale

  val parameters = (-1).to(d+1)
  def inside(t: int): bool = 0 <= t and t <= d and bounded(scaled(line, box, t), box, d)

  invariant axisExact = 0.to(d).forall(t => {
    val p = scaled(line, box, t)
    and {
      includes(axis(line.a._1, line.b._1, box.left, box.right, d), t) ==
        (0 <= p._1 and p._1 <= (box.right-box.left)*d),
      includes(axis(line.a._2, line.b._2, box.top, box.bottom, d), t) ==
        (0 <= p._2 and p._2 <= (box.bottom-box.top)*d)
    }
  })
  invariant exactRange = parameters.forall(t => includes(interval, t) == inside(t))
  invariant privateCrop = and {
    (piece == []) == not(parameters.exists(t => inside(t))),
    piece != [] implies and {
      piece == [localPoint(line, box, interval.lo), localPoint(line, box, interval.hi)],
      bounded(piece.head(), box, 1), bounded(piece.nth(1), box, 1)
    }
  }

  // Characterize floor(x + 1/2) by its two inequalities, without division.
  pure def rounded(n: int, q: int, scale: int): bool = and {
    (2*q-1)*scale <= 2*n, 2*n < (2*q+1)*scale,
    n >= 0 implies q == (n + scale/2) / scale
  }
  invariant integerRound = parameters.forall(t => {
    val p = scaled(line, box, t)
    val q = localPoint(line, box, t)
    rounded(p._1, q._1, d) and rounded(p._2, q._2, d)
  })
  invariant reversePoint = parameters.forall(t => and {
    includes(interval, t) == includes(visibleRange(reverse(line), box), d-t),
    localPoint(line, box, t) == localPoint(reverse(line), box, d-t)
  })
  invariant reverseCrop = clip(reverse(line), box) ==
    (if (piece == []) [] else [piece.nth(1), piece.head()])
}
