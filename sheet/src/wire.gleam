import gleam/bit_array
import gleam/dynamic/decode
import gleam/json.{type Json}
import paper.{
  type Event, Animate, AnimateArrowRight, Draw, Erase, Event, Redo, Undo,
  UndoInk,
}

pub fn parse(line: String) -> Result(Event, json.DecodeError) {
  let decoder = {
    use id <- decode.field("id", decode.string)
    use base <- decode.field("base", decode.int)
    use edit <- decode.field("change", change())
    case bit_array.byte_size(bit_array.from_string(id)) {
      size if size > 0 && size <= 64 -> decode.success(Event(id, base, edit))
      _ -> decode.failure(Event("", 0, Draw([])), "operation ID")
    }
  }
  json.parse(line, decoder)
}

fn change() -> decode.Decoder(paper.Change) {
  use tag <- decode.field("kind", decode.string)
  case tag {
    "draw" -> {
      let point = {
        use values <- decode.then(decode.list(decode.int))
        case values {
          [x, y] -> decode.success(#(x, y))
          _ -> decode.failure(#(0, 0), "coordinate pair")
        }
      }
      use points <- decode.field("points", decode.list(point))
      decode.success(Draw(points))
    }
    "erase" -> {
      use target <- decode.field("stroke_id", decode.int)
      decode.success(Erase(target))
    }
    "animate_left_to_right" -> {
      use target <- decode.field("stroke_id", decode.int)
      decode.success(Animate(target))
    }
    "animate_arrow_right" -> {
      use target <- decode.field("stroke_id", decode.int)
      decode.success(AnimateArrowRight(target))
    }
    "undo" -> {
      use revision <- decode.field("animation", decode.int)
      decode.success(Undo(revision))
    }
    "undo_ink" -> {
      use edit <- decode.field("edit", decode.int)
      decode.success(UndoInk(edit))
    }
    "redo" -> {
      use edit <- decode.field("edit", decode.int)
      decode.success(Redo(edit))
    }
    _ -> decode.failure(Draw([]), "known change")
  }
}

pub fn encode(event: Event) -> Json {
  let fields = case event.change {
    Draw(points) -> {
      let pairs = json.array(points, fn(p) { json.array([p.0, p.1], json.int) })
      [#("kind", json.string("draw")), #("points", pairs)]
    }
    Erase(id) -> [#("kind", json.string("erase")), #("stroke_id", json.int(id))]
    Animate(id) -> [
      #("kind", json.string("animate_left_to_right")),
      #("stroke_id", json.int(id)),
    ]
    AnimateArrowRight(id) -> [
      #("kind", json.string("animate_arrow_right")),
      #("stroke_id", json.int(id)),
    ]
    Undo(id) -> [#("kind", json.string("undo")), #("animation", json.int(id))]
    UndoInk(id) -> [#("kind", json.string("undo_ink")), #("edit", json.int(id))]
    Redo(id) -> [#("kind", json.string("redo")), #("edit", json.int(id))]
  }
  json.object([
    #("id", json.string(event.id)),
    #("base", json.int(event.base)),
    #("change", json.object(fields)),
  ])
}
