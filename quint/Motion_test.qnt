module Motion_test {
  import Motion.* from "./Motion"

  observation beforeStart = time < 0 and distance == 0 and arrow.tip == route.head().origin
  observation growing = 0 < w and w == distance
  observation atJoint = time == 512 and leg == route.head() and arrow.tip == route.nth(1).origin
  observation turned = time == 513 and leg == route.nth(1)
  observation fullyGrown = w == 18*scale and distance > w
  observation finished = time > 1024 and distance == total*scale
  observation diagonal = leg.unit._1 > 0 and leg.unit._2 != 0 and distance > 0

  action frame(t: int): bool = all { route' = bend((5, 0), 50), time' = t }
  run clampedTest = frame(-1)
    .expect(beforeStart and arrow.left == arrow.tip and arrow.right == arrow.tip)
    .then(frame(1536))
    .expect(finished and fullyGrown and arrow.tip == (48*scale, -49*scale))

  run jointTest = frame(512)
    .expect(atJoint and arrow.left == (30*scale, scale - 54*scale/5))
    .then(frame(513))
    .expect(turned and arrow.tip._2 < scale and arrow.left._2 > arrow.tip._2)

  run widthTest = frame(128).expect(growing)
    .then(frame(900)).expect(fullyGrown)
    .then(all { route' = bend((3, 4), 5), time' = 512 })
    .expect(atJoint and diagonal and w == 11*scale/5 and arrow.tip == (scale, 5*scale))
}
