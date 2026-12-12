import gleam/dict.{type Dict}
import gleam/list
import gleam/option.{type Option, None, Some}

pub type Change {
  Draw(points: List(#(Int, Int)))
  Animate(stroke_id: Int)
  AnimateArrowRight(stroke_id: Int)
  Undo(animation: Int)
}

pub type Event {
  Event(id: String, base: Int, change: Change)
}

pub type State {
  State(
    revision: Int,
    events: List(Event),
    ids: Dict(String, Event),
    animation: Option(Int),
  )
}

pub type Decision {
  Append(State)
  Retry(revision: Int)
  Reject(reason: String)
}

pub fn new() -> State {
  State(0, [], dict.new(), None)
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
          revision,
          [event, ..state.events],
          dict.insert(state.ids, event.id, event),
          state.animation,
        )
      case event.change {
        Draw(points) ->
          case valid_points(points) {
            True -> Append(next)
            False -> Reject("invalid")
          }
        Animate(id) | AnimateArrowRight(id) if state.animation == None -> {
          case list.any(state.events, can_animate(_, id)) {
            True -> Append(State(..next, animation: Some(revision)))
            False -> Reject("invalid")
          }
        }
        Undo(id) if state.animation == Some(id) ->
          Append(State(..next, animation: None))
        _ -> Reject("invalid")
      }
    }
  }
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
