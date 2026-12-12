// Model of an already validated edit on the unbounded sheet.
datatype Point = Point(x: int, y: int)
datatype Stroke = Stroke(id: nat, points: seq<Point>)
datatype Playback = Still | Motion(stroke: nat, arrow: bool, keptAt: nat)
datatype Page = Page(ink: seq<Stroke>, effect: Playback, revision: nat)

predicate Visible(page: Page, selected: nat) {
  exists i :: 0 <= i < |page.ink| && page.ink[i].id == selected
}

function Keep(page: Page, selected: nat, arrow: bool): Page
  requires page.effect.Still?
  requires Visible(page, selected)
{
  Page(page.ink, Motion(selected, arrow, page.revision + 1), page.revision + 1)
}

function Undo(page: Page, keptAt: nat): Page
  requires page.effect.Motion? && page.effect.keptAt == keptAt
{
  Page(page.ink, Still, page.revision + 1)
}

lemma UndoRestoresInk(page: Page, selected: nat, arrow: bool)
  requires page.effect.Still?
  requires Visible(page, selected)
  ensures Keep(page, selected, arrow).effect == Motion(selected, arrow, page.revision + 1)
  ensures Keep(page, selected, arrow).ink == page.ink
  ensures Undo(Keep(page, selected, arrow), page.revision + 1)
          == Page(page.ink, page.effect, page.revision + 2)
{
}
