module Ink_test {
  import Ink.* from "./Ink"

  observation placed = approved and state.ink.length() == before.ink.length() + 1
  observation discarded = not(approved) and shown and offer != diagonal and state == before
  observation refused = approved and not(shown) and state == before
  observation stale = approved and shown and before.revision != pic.revision and state == before
  observation worldEdge = placed and pic.origin._2 == -4000000

  run placeOnceTest = init
    .then(review(false, snapshot, diagonal))
    .expect(state == page)
    .then(review(true, snapshot, diagonal))
    .expect(placed and state.ink.nth(1) == { id: 3, points: [(-2, 1), (1, 5)] })
    .then(review(true, snapshot, diagonal))
    .expect(stale)

  run outsideTest = init
    .then(review(true, snapshot, { ...diagonal, points: [(-1, 0), (1, 1)] }))
    .expect(refused)
    .then(review(true, { ...snapshot, origin: (3999998, 0) }, diagonal))
    .expect(refused)
    .then(review(true, { ...snapshot, origin: (3999997, -4000000) }, diagonal))
    .expect(worldEdge and state.ink.nth(1).points == [(3999997, -4000000), (4000000, -3999996)])

  pure val full = range(0, 512).foldl([], (pts, i) => pts.append((i % 2, 0)))
  run pointLimitTest = init
    .then(review(true, snapshot, { ...diagonal, points: full.append((1, 2)) }))
    .expect(refused)
    .then(review(true, snapshot, { ...diagonal, points: full }))
    .expect(placed and state.ink.nth(1).points.length() == 512)
}
