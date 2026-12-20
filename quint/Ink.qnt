module Ink {
  type Point = (int, int)
  type Stroke = { id: int, points: List[Point] }
  type Playback = Still | Motion({ stroke: int, arrow: bool, keptAt: int })
  type Page = { ink: List[Stroke], effect: Playback, revision: int }
  type Picture = { origin: Point, w: int, h: int, revision: int }
  type InkOffer = { revision: int, points: List[Point] }

  var state: Page
  var before: Page
  var approved: bool
  var pic: Picture
  var offer: InkOffer
  pure val page: Page = { ink: [{ id: 1, points: [(0, 0), (1, 1)] }],
    effect: Motion({ stroke: 1, arrow: true, keptAt: 2 }), revision: 2 }
  pure val snapshot: Picture = { origin: (-2, 1), w: 3, h: 4, revision: 2 }
  pure val diagonal: InkOffer = { revision: 2, points: [(0, 0), (3, 4)] }
  action init = all { before' = page, state' = page, approved' = false, pic' = snapshot, offer' = diagonal }

  pure def world(p: Picture, pt: Point): Point = (p.origin._1 + pt._1, p.origin._2 + pt._2)
  pure def inPicture(p: Picture, pt: Point): bool = {
    val w = world(p, pt)
    0 <= pt._1 and pt._1 <= p.w and 0 <= pt._2 and pt._2 <= p.h and
      -4000000 <= w._1 and w._1 <= 4000000 and -4000000 <= w._2 and w._2 <= 4000000
  }
  pure def showInk(p: Picture, o: InkOffer): bool = {
    val pts = o.points
    p.revision == o.revision and 2 <= pts.length() and pts.length() <= 512 and
      pts.indices().exists(i => pts.nth(i) != pts.head()) and
      pts.indices().forall(i => inPicture(p, pts.nth(i)))
  }
  pure def translateInk(p: Picture, o: InkOffer): List[Point] =
    o.points.foldl([], (pts, pt) => pts.append(world(p, pt)))
  pure def reviewInk(s: Page, p: Picture, o: InkOffer, keep: bool): Page = {
    val r = s.revision + 1
    if (keep and s.revision == p.revision and showInk(p, o))
      { ...s, revision: r, ink: s.ink.append({ id: r, points: translateInk(p, o) }) }
    else s
  }

  action review(keep: bool, p: Picture, o: InkOffer): bool = all {
    before' = state, state' = reviewInk(state, p, o, keep), approved' = keep, pic' = p, offer' = o
  }
  action step = {
    nondet origin = Set((-2, 1), (3999998, -4000000)).oneOf()
    nondet points = Set(diagonal.points, [(1, 2), (1, 2), (2, 3)], [(0, 0), (0, 0)],
      [(0, 1)], [(0, 0), (3, 5)]).oneOf()
    nondet r = Set(1, 2).oneOf()
    nondet keep = Set(false, true).oneOf()
    review(keep, { ...snapshot, origin: origin }, { revision: r, points: points })
  }

  val shown = showInk(pic, offer)
  invariant staysInPicture = shown implies {
    val placed = translateInk(pic, offer)
    placed.length() == offer.points.length() and offer.points.indices().forall(i => {
      val pt = placed.nth(i)
      val x = pt._1 - pic.origin._1
      val y = pt._2 - pic.origin._2
      0 <= x and x <= pic.w and 0 <= y and y <= pic.h and (x, y) == offer.points.nth(i)
    })
  }
  invariant oneApprovedStroke = {
    val kept = reviewInk(before, pic, offer, true)
    val stroke = { id: before.revision + 1, points: translateInk(pic, offer) }
    and {
      state == (if (approved) kept else before),
      reviewInk(before, pic, offer, false) == before,
      kept == (if (shown and before.revision == pic.revision)
        { ...before, revision: stroke.id, ink: before.ink.append(stroke) } else before),
      reviewInk(kept, pic, offer, true) == kept
    }
  }
}
