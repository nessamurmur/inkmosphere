module Crop_test {
  import Crop.* from "./Crop"

  observation empty = piece == []
  observation partial = piece != [] and (interval.lo > 0 or interval.hi < d)
  observation halfUnit = partial and {
    val p = scaled(line, box, interval.lo)
    p._1 % d == d/2 or p._2 % d == d/2
  }
  observation backwards = partial and line.a._1 > line.b._1
  observation tangent = interval.lo == interval.hi

  pure val square = { left: 0, top: 0, right: 2, bottom: 2 }
  run halfUnitTest = all {
    clip({ a: (-1, 0), b: (3, 2) }, square) == [(0, 1), (2, 2)],
    clip({ a: (3, 2), b: (-1, 0) }, square) == [(2, 2), (0, 1)]
  }
  run cornerTest = all {
    clip({ a: (-1, 1), b: (1, -1) }, square) == [(0, 0), (0, 0)],
    clip({ a: (-1, 0), b: (0, -1) }, square) == []
  }
  run parallelTest = all {
    clip({ a: (-1, 2), b: (3, 2) }, square) == [(0, 2), (2, 2)],
    clip({ a: (-1, 3), b: (3, 3) }, square) == []
  }
  run scaledBoundsTest = 1.to(5).forall(d =>
    (-2).to(2).forall(lo => (-2).to(2).forall(hi => (-3).to(3).forall(x =>
      (lo*d <= x*d and x*d < hi*d) implies (lo <= x and x < hi)))))
  run oddDenominatorTest = 1.to(9).forall(scale =>
    (-20).to(20).forall(n => rounded(n, roundHalfUp(n, scale), scale)))
}
