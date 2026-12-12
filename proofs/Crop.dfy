include "Undo.dfy"

// Exact parametric clipping of one signed segment to a rectangular crop.
// Offset and round only after selecting the common range of parameters.
datatype Box = Box(left: int, top: int, right: int, bottom: int)
datatype Interval = Interval(lo: real, hi: real)
datatype Segment = Segment(a: Point, b: Point)
datatype Result = Empty | Piece(start: Point, finish: Point)

function Axis(a: int, b: int, lo: int, hi: int): Interval {
  if a == b then
    (if lo <= a <= hi then Interval(0.0, 1.0) else Interval(1.0, 0.0))
  else if a < b then Interval(((lo-a) as real) / ((b-a) as real),
                               ((hi-a) as real) / ((b-a) as real))
  else Interval(((a-hi) as real) / ((a-b) as real),
                ((a-lo) as real) / ((a-b) as real))
}

function At(a: int, b: int, t: real): real { (a as real) + t * ((b-a) as real) }

predicate Includes(i: Interval, t: real) { i.lo <= t <= i.hi }

lemma AxisExact(a: int, b: int, lo: int, hi: int, t: real)
  requires 0.0 <= t <= 1.0
  ensures Includes(Axis(a,b,lo,hi),t) <==> (lo as real) <= At(a,b,t) <= (hi as real)
{
  if a < b {
    var d := (b-a) as real;
    assert 0.0 < d;
    assert ((lo-a) as real) / d <= t <==> ((lo-a) as real) <= t*d;
    assert ((hi-a) as real) / d >= t <==> ((hi-a) as real) >= t*d;
  } else if a > b {
    var d := (a-b) as real;
    assert 0.0 < d;
    assert ((a-hi) as real) / d <= t <==> ((a-hi) as real) <= t*d;
    assert ((a-lo) as real) / d >= t <==> ((a-lo) as real) >= t*d;
    assert t*((b-a) as real) == -t*d;
  }
}

function Both(i: Interval, j: Interval): Interval {
  Interval(if i.lo >= j.lo then i.lo else j.lo, if i.hi <= j.hi then i.hi else j.hi)
}

function VisibleRange(s: Segment, box: Box): Interval {
  Both(Interval(0.0,1.0),
       Both(Axis(s.a.x,s.b.x,box.left,box.right), Axis(s.a.y,s.b.y,box.top,box.bottom)))
}

predicate Inside(s: Segment, box: Box, t: real) {
  0.0 <= t <= 1.0 &&
  (box.left as real) <= At(s.a.x,s.b.x,t) <= (box.right as real) &&
  (box.top as real) <= At(s.a.y,s.b.y,t) <= (box.bottom as real)
}

lemma ExactRange(s: Segment, box: Box, t: real)
  ensures Includes(VisibleRange(s,box),t) <==> Inside(s,box,t)
{
  if 0.0 <= t <= 1.0 {
    AxisExact(s.a.x,s.b.x,box.left,box.right,t);
    AxisExact(s.a.y,s.b.y,box.top,box.bottom,t);
  }
}

function LocalPoint(s: Segment, box: Box, t: real): Point {
  Point((At(s.a.x,s.b.x,t)-(box.left as real)+0.5).Floor,
        (At(s.a.y,s.b.y,t)-(box.top as real)+0.5).Floor)
}

predicate Bounded(p: Point, box: Box) {
  0 <= p.x <= box.right-box.left && 0 <= p.y <= box.bottom-box.top
}

function Clip(s: Segment, box: Box): Result {
  var i := VisibleRange(s,box);
  if i.lo > i.hi then Empty
  else Piece(LocalPoint(s,box,i.lo), LocalPoint(s,box,i.hi))
}

lemma PrivateCrop(s: Segment, box: Box)
  ensures Clip(s,box).Empty? <==> !(exists t: real :: Inside(s,box,t))
  ensures Clip(s,box).Piece? ==>
    Bounded(Clip(s,box).start,box) && Bounded(Clip(s,box).finish,box)
{
  var i := VisibleRange(s,box);
  if i.lo <= i.hi {
    ExactRange(s,box,i.lo);
    ExactRange(s,box,i.hi);
    assert Inside(s,box,i.lo);
  } else {
    forall t: real
      ensures !Inside(s,box,t)
    { ExactRange(s,box,t); }
  }
}

lemma ScaledBounds(lo: real, x: real, hi: real, d: real)
  requires d > 0.0 && lo*d <= x*d < hi*d
  ensures lo <= x < hi
{}

// Fraction.local in the Rust renderer uses integer division. Show that
// its tie rule is exactly the Floor(x + 0.5) used in LocalPoint.
lemma IntegerRound(scaled: nat, d: nat)
  requires d > 0
  ensures (scaled + d/2)/d == ((scaled as real)/(d as real) + 0.5).Floor
{
  var q := (scaled + d/2)/d;
  assert d/2 * 2 <= d < d/2 * 2 + 2;
  assert q*d <= scaled+d/2 < (q+1)*d;
  assert 2*(q*d) <= 2*scaled+d < 2*((q+1)*d);
  var y := (scaled as real)/(d as real) + 0.5;
  assert 2.0*(y*(d as real)) == ((2*scaled + d) as real);
  var den := d as real;
  assert den > 0.0;
  assert (q*d) as real == (q as real)*den;
  assert ((q+1)*d) as real == ((q+1) as real)*den;
  assert (q as real)*den <= y*den < ((q+1) as real)*den;
  ScaledBounds(q as real, y, (q+1) as real, den);
}
