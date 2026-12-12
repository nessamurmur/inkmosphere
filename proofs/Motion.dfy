// One straight leg of a route, in paper coordinates. The caller chooses
// the leg by cumulative path length and supplies its unit direction.
datatype Vec = Vec(x: real, y: real)
datatype Head = Head(left: Vec, tip: Vec, right: Vec)

function Projection(a: Vec, b: Vec, u: Vec): real {
  (b.x-a.x)*u.x + (b.y-a.y)*u.y
}

function Width(total: real, travelled: real): real {
  var nominal := if total*0.22 < 18.0 then total*0.22 else 18.0;
  if travelled < nominal then travelled else nominal
}

function Advance(a: Vec, u: Vec, d: real): Vec {
  Vec(a.x + d*u.x, a.y + d*u.y)
}

function Arrowhead(a: Vec, u: Vec, d: real, total: real, travelled: real): Head {
  var t := Advance(a,u,d);
  var w := Width(total,travelled);
  var back := Advance(t,u,-w);
  var normal := Vec(u.y,-u.x);
  Head(Advance(back,normal,0.6*w), t, Advance(back,normal,-0.6*w))
}

predicate Unit(u: Vec) { u.x*u.x + u.y*u.y == 1.0 }

lemma TravelAlongLeg(a: Vec, u: Vec, first: real, last: real)
  requires Unit(u) && 0.0 <= first < last
  ensures Projection(Advance(a,u,first),Advance(a,u,last),u) == last-first
  ensures u.x > 0.0 ==> Advance(a,u,first).x < Advance(a,u,last).x
{
  assert Projection(Advance(a,u,first),Advance(a,u,last),u)
         == (last-first)*(u.x*u.x + u.y*u.y);
}

lemma HeadFacesForward(a: Vec, u: Vec, d: real, total: real, travelled: real)
  requires Unit(u) && 0.0 <= d <= travelled && 0.0 < travelled <= total
  ensures 0.0 < Width(total,travelled) <= travelled && Width(total,travelled) <= 18.0
  ensures var h := Arrowhead(a,u,d,total,travelled);
          Projection(h.left,h.tip,u) == Width(total,travelled) &&
          Projection(h.right,h.tip,u) == Width(total,travelled) &&
          Projection(h.right,h.left,Vec(u.y,-u.x)) == 1.2*Width(total,travelled)
{
  var h := Arrowhead(a,u,d,total,travelled);
  var w := Width(total,travelled);
  assert Projection(h.left,h.tip,u) == w*(u.x*u.x+u.y*u.y);
  assert Projection(h.right,h.tip,u) == w*(u.x*u.x+u.y*u.y);
  assert Projection(h.right,h.left,Vec(u.y,-u.x)) == 1.2*w*(u.x*u.x+u.y*u.y);
}
