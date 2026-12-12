import gleam/erlang/process
import paper.{Animate, Draw, Event, Undo}
import paper_sheet.{Accepted, Commit, Events, Rejected, Snapshot}

@external(erlang, "test_path", "new")
fn temp_path() -> String

@external(erlang, "file", "delete")
fn clean(path: String) -> Nil

pub fn supervisor_reopens_log_and_retry_is_idempotent_test() {
  let path = temp_path()
  let name = process.new_name("test_sheet")
  let assert Ok(supervisor) = paper_sheet.start(path, name)
  let sheet = process.named_subject(name)
  let first = Event("one", 0, Draw([#(200, 20), #(40, 50)]))
  let second = Event("two", 1, Draw([#(75, 140), #(650, 135)]))
  let keep = Event("keep", 2, Animate(1))
  assert paper_sheet.call(sheet, Commit(first)) == Accepted(1)
  assert paper_sheet.call(sheet, Commit(second)) == Accepted(2)
  assert paper_sheet.call(sheet, Commit(Event("stale", 1, Animate(1))))
    == Rejected("stale")
  assert paper_sheet.call(sheet, Commit(keep)) == Accepted(3)
  let assert Ok(before) = process.named(name)
  process.kill(before)
  let after = wait_for_replacement(name, before, 200)
  assert after != before
  assert paper_sheet.call(sheet, Commit(keep)) == Accepted(3)
  assert paper_sheet.call(sheet, Snapshot) == Events([first, second, keep])
  let undo = Event("undo", 3, Undo(3))
  assert paper_sheet.call(sheet, Commit(undo)) == Accepted(4)
  assert paper_sheet.call(sheet, Commit(keep)) == Accepted(3)
  assert paper_sheet.call(sheet, Snapshot)
    == Events([first, second, keep, undo])
  process.unlink(supervisor.pid)
  process.kill(supervisor.pid)
  clean(path)
}

fn wait_for_replacement(
  name: process.Name(a),
  old: process.Pid,
  attempts: Int,
) -> process.Pid {
  case process.named(name) {
    Ok(pid) if pid != old -> pid
    _ if attempts == 0 -> panic as "Sheet was not restarted"
    _ -> {
      process.sleep(5)
      wait_for_replacement(name, old, attempts - 1)
    }
  }
}
