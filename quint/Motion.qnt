module Motion {
  type Vec = (int, int)
  type Leg = { origin: Vec, unit: Vec, start: int, length: int }
  type Head = { left: Vec, tip: Vec, right: Vec }
  var route: List[Leg]
  var time: int

  // Directions are in fifths. Keep 1/1024 frames, 11/50 width, 3/5 wings
  // and the direction products exact until the canvas comparison.
  pure val scale = 1024 * 50 * 5 * 5
  pure def normal(u: Vec): Vec = (u._2, -u._1)
  pure def advance(a: Vec, u: Vec, distance: int): Vec =
    (a._1 + distance*u._1/5, a._2 + distance*u._2/5)
  pure def projection(a: Vec, b: Vec, u: Vec): int =
    (b._1 - a._1)*u._1 + (b._2 - a._2)*u._2

  pure def travelled(total: int, t: int): int =
    if (t <= 0) 0 else if (t >= 1024) total*scale else total*t*(scale/1024)
  pure def legAt(legs: List[Leg], distance: int): Leg =
    legs.select(l => distance <= (l.start + l.length)*scale).head()
  pure def width(total: int, runLength: int): int = {
    val nominal = total*11*(scale/50)
    val capped = if (nominal < 18*scale) nominal else 18*scale
    if (runLength < capped) runLength else capped
  }
  pure def arrowhead(leg: Leg, total: int, runLength: int): Head = {
    val u = leg.unit
    val tip = advance(leg.origin, u, runLength - leg.start*scale)
    val w = width(total, runLength)
    val back = advance(tip, u, -w)
    { left: advance(back, normal(u), 3*w/5), tip: tip,
      right: advance(back, normal(u), -3*w/5) }
  }

  pure def bend(u: Vec, len: int): List[Leg] = {
    val a = (-2*scale, scale)
    [{ origin: a, unit: u, start: 0, length: len },
     { origin: advance(a, u, len*scale), unit: normal(u), start: len, length: len }]
  }
  pure val times = Set(-1, 0, 1, 128, 512, 513, 900, 1024, 1536)
  action init = {
    nondet u = Set((5, 0), (-5, 0), (0, 5), (0, -5), (3, 4), (-4, 3), (4, -3), (-3, -4)).oneOf()
    nondet len = Set(5, 25, 50).oneOf()
    nondet t = times.oneOf()
    all { route' = bend(u, len), time' = t }
  }
  action step = {
    nondet t = times.oneOf()
    all { route' = route, time' = t }
  }

  val total = route.head().length * 2
  val distance = travelled(total, time)
  val leg = legAt(route, distance)
  val arrow = arrowhead(leg, total, distance)
  val w = width(total, distance)

  val u = leg.unit
  val along = distance - leg.start*scale
  invariant travelAlongLeg = and {
    u._1*u._1 + u._2*u._2 == 25,
    0 <= along and along <= leg.length*scale,
    Set(0, along, leg.length*scale).forall(first =>
      Set(along, leg.length*scale).forall(last => first < last implies {
        val a = advance(leg.origin, u, first)
        val b = advance(leg.origin, u, last)
        projection(a, b, u) == 5*(last-first) and (u._1 > 0 implies a._1 < b._1)
      })),
    arrow.tip == advance(leg.origin, u, along)
  }
  pure def facesForward(arrow: Head, u: Vec, w: int): bool = and {
    projection(arrow.left, arrow.tip, u) == 5*w,
    projection(arrow.right, arrow.tip, u) == 5*w,
    projection(arrow.right, arrow.left, (u._2, -u._1)) == 6*w
  }
  invariant headFacesForward = and {
    (distance > 0) == (w > 0), 0 <= w and w <= distance, w <= 18*scale,
    facesForward(arrow, u, w),
    // Also check zero travel on a new leg after a positive approach.
    distance == route.nth(1).start*scale implies
      facesForward(arrowhead(route.nth(1), total, distance), route.nth(1).unit, w)
  }
}
