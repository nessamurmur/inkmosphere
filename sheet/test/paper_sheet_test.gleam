import gleam/json
import gleeunit
import paper.{Animate, Append, Draw, Event, Reject, Retry, Undo}
import wire

pub fn main() -> Nil {
  gleeunit.main()
}

pub fn reject_stale_and_preserve_retry_after_undo_test() {
  let line = Event("one", 0, Draw([#(200, 20), #(40, 50)]))
  let assert Append(a) = paper.decide(paper.new(), line)
  let assert Reject("stale") = paper.decide(a, Event("new", 0, Animate(1)))
  let assert Reject("id_conflict") =
    paper.decide(a, Event("one", 1, Animate(1)))
  let keep = Event("keep", 1, Animate(1))
  let assert Append(b) = paper.decide(a, keep)
  let assert Append(c) = paper.decide(b, Event("undo", 2, Undo(2)))
  let assert Retry(2) = paper.decide(c, keep)
  assert c.revision == 3
}

pub fn round_trip_test() {
  let line = Event("a", 0, Draw([#(30, 80), #(40, 12)]))
  let decoded = line |> wire.encode |> json.to_string |> wire.parse
  assert decoded == Ok(line)
}

pub fn world_coordinates_round_trip_and_bound_test() {
  let line = Event("far", 0, Draw([#(-524, 880), #(404_000, -103_400)]))
  let assert Append(state) = paper.decide(paper.new(), line)
  assert line |> wire.encode |> json.to_string |> wire.parse == Ok(line)
  let assert Reject("invalid") =
    paper.decide(state, Event("limit", 1, Draw([#(-4_000_001, 0)])))
  assert state.revision == 1
}

pub fn arrow_has_its_own_wire_identity_and_exact_retry_test() {
  let first = Event("one", 0, Draw([#(280, 30), #(4, 20)]))
  let assert Append(a) = paper.decide(paper.new(), first)
  let arrow = Event("arrow", 1, paper.AnimateArrowRight(1))
  assert arrow |> wire.encode |> json.to_string |> wire.parse == Ok(arrow)
  let assert Append(b) = paper.decide(a, arrow)
  let assert Retry(2) = paper.decide(b, arrow)
  let assert Reject("id_conflict") =
    paper.decide(b, Event("arrow", 1, Animate(1)))
  let assert Reject("invalid") = paper.decide(b, Event("second", 2, Animate(1)))
  let assert Append(c) = paper.decide(b, Event("undo", 2, Undo(2)))
  let assert Retry(2) = paper.decide(c, arrow)
  assert c.revision == 3
}

pub fn corrections_reject_hidden_strokes_and_abandoned_redo_test() {
  let ink = Event("ink", 0, Draw([#(-20, 3), #(35, 4)]))
  let erase = Event("erase", 1, paper.Erase(1))
  let undo = Event("undo", 2, paper.UndoInk(2))
  let redo = Event("redo", 3, paper.Redo(2))
  let assert Append(a) = paper.decide(paper.new(), ink)
  let assert Append(b) = paper.decide(a, erase)
  let assert Reject("invalid") =
    paper.decide(b, Event("again", 2, paper.Erase(1)))
  let assert Reject("invalid") = paper.decide(b, Event("hidden", 2, Animate(1)))
  let assert Reject("invalid") =
    paper.decide(b, Event("order", 2, paper.UndoInk(1)))
  let assert Append(c) = paper.decide(b, undo)
  let assert Retry(2) = paper.decide(c, erase)
  let assert Append(d) = paper.decide(c, redo)
  let assert Retry(3) = paper.decide(d, undo)
  let assert Retry(4) = paper.decide(d, redo)
  let assert Reject("invalid") =
    paper.decide(d, Event("repeat", 4, paper.Redo(2)))
  let assert Append(branch) = paper.decide(c, Event("branch", 3, Animate(1)))
  let assert Reject("invalid") =
    paper.decide(branch, Event("late", 4, paper.Redo(2)))
  let assert Reject("invalid") =
    paper.decide(branch, Event("ink only", 4, paper.UndoInk(4)))
  assert erase |> wire.encode |> json.to_string |> wire.parse == Ok(erase)
  assert undo |> wire.encode |> json.to_string |> wire.parse == Ok(undo)
  assert redo |> wire.encode |> json.to_string |> wire.parse == Ok(redo)
}
