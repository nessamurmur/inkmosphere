// Independent model of an already validated edit. No Rust or I/O is verified here.
datatype Point = Point(x: nat, y: nat)
datatype Stroke = Stroke(id: nat, points: seq<Point>)
datatype Playback = Still | Reveal(stroke: nat, keptAt: nat)
datatype Page = Page(ink: seq<Stroke>, effect: Playback, revision: nat)

function Keep(page: Page, selected: nat): Page
  requires page.effect.Still?
  requires exists i :: 0 <= i < |page.ink| && page.ink[i].id == selected
{
  Page(page.ink, Reveal(selected, page.revision + 1), page.revision + 1)
}

function Undo(page: Page, keptAt: nat): Page
  requires page.effect.Reveal? && page.effect.keptAt == keptAt
{
  Page(page.ink, Still, page.revision + 1)
}

lemma UndoRestoresInk(page: Page, selected: nat)
  requires page.effect.Still?
  requires exists i :: 0 <= i < |page.ink| && page.ink[i].id == selected
  ensures Keep(page, selected).effect == Reveal(selected, page.revision + 1)
  ensures Keep(page, selected).ink == page.ink
  ensures Undo(Keep(page, selected), page.revision + 1)
          == Page(page.ink, page.effect, page.revision + 2)
{
}
