include "Undo.dfy"

// The snapshot has already been clipped and matched to its share. Its
// top-left origin stays local, even when negative or beyond the viewport.
datatype Picture = Picture(origin: Point, w: nat, h: nat, revision: nat)
datatype InkOffer = InkOffer(revision: nat, points: seq<Point>)

function World(pic: Picture, local: Point): Point {
  Point(pic.origin.x + local.x, pic.origin.y + local.y)
}

predicate InPicture(pic: Picture, p: Point) {
  0 <= p.x <= pic.w && 0 <= p.y <= pic.h &&
  -4000000 <= World(pic,p).x <= 4000000 && -4000000 <= World(pic,p).y <= 4000000
}

predicate ShowInk(pic: Picture, offer: InkOffer) {
  pic.revision == offer.revision &&
  2 <= |offer.points| <= 512 &&
  (exists k :: 0 <= k < |offer.points| && offer.points[k] != offer.points[0]) &&
  (forall k :: 0 <= k < |offer.points| ==> InPicture(pic,offer.points[k]))
}

function TranslateInk(pic: Picture, offer: InkOffer): seq<Point> {
  seq(|offer.points|, i requires 0 <= i < |offer.points| => World(pic,offer.points[i]))
}

function ReviewInk(page: Page, pic: Picture, offer: InkOffer, keep: bool): Page {
  if keep && page.revision == pic.revision && ShowInk(pic,offer)
  then Page(page.ink + [Stroke(page.revision+1,TranslateInk(pic,offer))],
            page.effect,page.revision+1)
  else page
}

lemma StaysInPicture(pic: Picture, offer: InkOffer, i: int)
  requires ShowInk(pic,offer)
  requires 0 <= i < |offer.points|
  ensures var pt := TranslateInk(pic,offer)[i];
          pic.origin.x <= pt.x <= pic.origin.x + pic.w &&
          pic.origin.y <= pt.y <= pic.origin.y + pic.h &&
          Point(pt.x - pic.origin.x, pt.y - pic.origin.y) == offer.points[i]
{
  assert InPicture(pic,offer.points[i]);
}

lemma OneApprovedStroke(page: Page, pic: Picture, offer: InkOffer)
  ensures ReviewInk(page,pic,offer,false) == page
  ensures page.revision != pic.revision || !ShowInk(pic,offer)
          ==> ReviewInk(page,pic,offer,true) == page
  ensures var kept := ReviewInk(page,pic,offer,true);
          ReviewInk(kept,pic,offer,true) == kept && kept.effect == page.effect &&
          (kept != page ==> kept.revision == page.revision+1 &&
            |kept.ink| == |page.ink|+1 && kept.ink[..|page.ink|] == page.ink)
{
  assert (page.ink + [Stroke(page.revision+1,TranslateInk(pic,offer))])[..|page.ink|] == page.ink;
}
