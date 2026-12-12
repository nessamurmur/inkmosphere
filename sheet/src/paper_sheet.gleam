import gleam/erlang/process.{type Name, type Subject}
import gleam/io
import gleam/json
import gleam/list
import gleam/otp/actor
import gleam/otp/static_supervisor as supervisor
import gleam/otp/supervision
import gleam/result
import paper.{type Event, type State, Append, Reject, Retry}
import wire

@external(erlang, "journal", "load")
fn load(path: String) -> Result(List(String), String)

@external(erlang, "journal", "append")
fn append(path: String, line: String) -> Result(Nil, Nil)

@external(erlang, "journal", "read_line")
fn read_line() -> Result(String, Nil)

@external(erlang, "journal", "path")
fn log_path() -> String

pub type Command {
  Snapshot
  Commit(Event)
}

pub type Reply {
  Events(List(Event))
  Accepted(Int)
  Rejected(String)
}

pub type Request {
  Request(command: Command, reply: Subject(Reply))
}

fn recover(path: String) -> Result(State, String) {
  use lines <- result.try(load(path))
  list.try_fold(lines, paper.new(), fn(state, line) {
    case wire.parse(line) {
      Error(_) -> Error("Invalid sheet record")
      Ok(event) ->
        case paper.decide(state, event) {
          Append(next) -> Ok(next)
          _ -> Error("Inconsistent sheet history")
        }
    }
  })
}

fn handle(
  path: String,
  state: State,
  request: Request,
) -> actor.Next(State, Request) {
  let Request(command, reply) = request
  case command {
    Snapshot -> {
      actor.send(reply, Events(list.reverse(state.events)))
      actor.continue(state)
    }
    Commit(event) ->
      case paper.decide(state, event) {
        Reject(reason) -> {
          actor.send(reply, Rejected(reason))
          actor.continue(state)
        }
        Retry(revision) -> {
          actor.send(reply, Accepted(revision))
          actor.continue(state)
        }
        Append(next) ->
          case append(path, json.to_string(wire.encode(event))) {
            Ok(_) -> {
              actor.send(reply, Accepted(next.revision))
              actor.continue(next)
            }
            Error(_) -> {
              actor.send(reply, Rejected("storage"))
              actor.stop_abnormal("Could not sync sheet")
            }
          }
      }
  }
}

pub fn start(
  path: String,
  name: Name(Request),
) -> actor.StartResult(supervisor.Supervisor) {
  let worker =
    supervision.worker(fn() {
      case recover(path) {
        Error(reason) -> Error(actor.InitFailed(reason))
        Ok(state) ->
          actor.new(state)
          |> actor.named(name)
          |> actor.on_message(fn(state, request) {
            handle(path, state, request)
          })
          |> actor.start
      }
    })
  supervisor.new(supervisor.OneForOne)
  |> supervisor.add(worker)
  |> supervisor.start
}

pub fn call(sheet: Subject(Request), command: Command) -> Reply {
  actor.call(sheet, 10_000, fn(reply) { Request(command, reply) })
}

fn serve(sheet: Subject(Request)) -> Nil {
  case read_line() {
    Error(_) -> Nil
    Ok(line) -> {
      let response = case line {
        "\"snapshot\"" -> call(sheet, Snapshot)
        _ ->
          case wire.parse(line) {
            Ok(event) -> call(sheet, Commit(event))
            Error(_) -> Rejected("invalid")
          }
      }
      let field = case response {
        Events(events) -> #("events", json.array(events, wire.encode))
        Accepted(revision) -> #("revision", json.int(revision))
        Rejected(reason) -> #("error", json.string(reason))
      }
      io.println(json.to_string(json.object([field])))
      serve(sheet)
    }
  }
}

pub fn main() -> Nil {
  let name = process.new_name("sheet")
  let assert Ok(_) = start(log_path(), name)
  serve(process.named_subject(name))
}
