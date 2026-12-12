import gleam/dict.{type Dict}
import gleam/list
import gleam/set.{type Set}

pub type Change {
  Draw(points: List(#(Int, Int)))
  Erase(stroke_id: Int)
  Animate(stroke_id: Int)
  AnimateArrowRight(stroke_id: Int)
  Undo(animation: Int)
  UndoInk(edit: Int)
  Redo(edit: Int)
}

pub type Event {
  Event(id: String, base: Int, change: Change)
}

pub type State {
  State(
    revision: Int,
    events: List(Event),
    ids: Dict(String, Event),
    visible: Set(Int),
    past: List(Event),
    future: List(Event),
  )
}

pub type Decision {
  Append(State)
  Retry(revision: Int)
  Reject(reason: String)
}

pub fn new() -> State {
  State(0, [], dict.new(), set.new(), [], [])
}

pub fn next_revision(current: Int, base: Int) -> Result(Int, Nil) {
  case base == current && current < 4_294_967_295 {
    True -> Ok(current + 1)
    False -> Error(Nil)
  }
}

pub fn decide(state: State, event: Event) -> Decision {
  case dict.get(state.ids, event.id) {
    Ok(old) if old == event -> Retry(old.base + 1)
    Ok(_) -> Reject("id_conflict")
    Error(_) -> fresh(state, event)
  }
}

fn fresh(state: State, event: Event) -> Decision {
  case next_revision(state.revision, event.base) {
    Error(_) -> Reject("stale")
    Ok(revision) -> {
      let next =
        State(
          ..state,
          revision: revision,
          events: [event, ..state.events],
          ids: dict.insert(state.ids, event.id, event),
        )
      case event.change {
        Draw(points) ->
          case valid_points(points) {
            True -> apply_edit(next, event, [])
            False -> Reject("invalid")
          }
        Erase(id) ->
          case set.contains(state.visible, id) {
            True -> apply_edit(next, event, [])
            False -> Reject("invalid")
          }
        Animate(id) | AnimateArrowRight(id) -> {
          case
            set.contains(state.visible, id)
            && active_motion(state) == Error(Nil)
            && list.any(state.past, can_animate(_, id))
          {
            True -> apply_edit(next, event, [])
            False -> Reject("invalid")
          }
        }
        Undo(id) ->
          case active_motion(state) {
            Ok(kept) if kept.base + 1 == id -> {
              // Earlier versions allowed undoing a motion after newer draws.
              let past = list.filter(state.past, fn(e) { e.base + 1 != id })
              Append(State(..next, past: past, future: [kept, ..state.future]))
            }
            _ -> Reject("invalid")
          }
        UndoInk(id) ->
          case state.past {
            [edit, ..rest] if edit.base + 1 == id -> {
              let moved =
                State(..next, past: rest, future: [edit, ..state.future])
              case edit.change {
                Draw(_) ->
                  Append(State(..moved, visible: set.delete(state.visible, id)))
                Erase(target) ->
                  Append(
                    State(..moved, visible: set.insert(state.visible, target)),
                  )
                _ -> Reject("invalid")
              }
            }
            _ -> Reject("invalid")
          }
        Redo(id) ->
          case state.future {
            [edit, ..rest] if edit.base + 1 == id -> apply_edit(next, edit, rest)
            _ -> Reject("invalid")
          }
      }
    }
  }
}

fn apply_edit(state: State, edit: Event, future: List(Event)) -> Decision {
  let visible = case edit.change {
    Draw(_) -> set.insert(state.visible, edit.base + 1)
    Erase(id) -> set.delete(state.visible, id)
    _ -> state.visible
  }
  Append(
    State(..state, visible: visible, past: [edit, ..state.past], future: future),
  )
}

fn active_motion(state: State) -> Result(Event, Nil) {
  list.find(state.past, fn(e) {
    case e.change {
      Animate(id) | AnimateArrowRight(id) -> set.contains(state.visible, id)
      _ -> False
    }
  })
}

fn can_animate(event: Event, target: Int) -> Bool {
  case event.change {
    Draw([#(x, _), ..rest]) if event.base + 1 == target ->
      list.any(rest, fn(point) { point.0 != x })
    _ -> False
  }
}

fn valid_points(points: List(#(Int, Int))) -> Bool {
  points != []
  && list.length(points) <= 16_384
  && list.all(points, fn(p) {
    p.0 >= -4_000_000
    && p.0 <= 4_000_000
    && p.1 >= -4_000_000
    && p.1 <= 4_000_000
  })
}
