// The checksummed event stream in mobile/src/journal.rs and sheet/src/journal.erl.
// Lynx checks the compiled Gleam sheet decisions. This model checks only the file
// format, crash recovery, and the Rust writer lock. Paper::apply is in History.qnt.
// Not modelled: oversized frames, event base and history checks, and writes that
// persist out of order. Either reader can open the file. The sheet takes no lock of
// its own: its desktop host holds the Rust lock, and its actor stops after a failed
// append so that recovery runs again.
module Journal {
  // Each symbol stands for a run of bytes. The 16-byte header is two symbols so a
  // crash can leave part of it. A frame is checksum, tab, JSON event, newline.
  // BadData keeps the old checksum. BadEvent has a valid checksum over invalid JSON.
  type Fault = Intact | BadHeader | BadChecksum | BadData | BadEvent | NoTab
  type Reader = Rust | Sheet
  type Writer = { open: bool, failed: bool, events: List[int] }
  type State = {
    file: List[str], holder: int, writers: int -> Writer,
    // Ghosts: every event whose newline reached the disk, the last recovered
    // paper, whether nothing was written since it was recovered, and any damage.
    committed: List[int], paper: List[int], settled: bool, fault: Fault
  }
  type Seen = Start | Opened | Busy | Refused | Appended | Torn | Closed | Damaged
  type Recovery = { ok: bool, events: List[int], kept: List[str] }
  type Step = { seen: Seen, next: State }
  type TraceOp =
    | Init
    | OpenFile({ p: int, reader: Reader })
    | Commit({ p: int, e: int })
    | Tear({ p: int, e: int, kept: int })
    | Close({ p: int })
    | Corrupt({ f: Fault, i: int })

  var state: State
  var before: State
  var seen: Seen
  var traceOp: TraceOp

  pure val PROCS = Set(1, 2)
  pure val EVENTS = Set(1, 2)
  // At most three committed events keep TLC to a few thousand states.
  pure val LIMIT = 3
  pure val header = ["Digital Paper", " 1\t"]
  pure val json = Map(1 -> "{1}", 2 -> "{2}")
  pure val crc = Map(1 -> "#1", 2 -> "#2")
  pure val closed: Writer = { open: false, failed: false, events: [] }
  pure val blank: State = {
    file: [], holder: 0, writers: PROCS.mapBy(_ => closed),
    committed: [], paper: [], settled: false, fault: Intact
  }

  action init = all { state' = blank, before' = blank, seen' = Start, traceOp' = Init }

  pure def frame(e: int): List[str] = [crc.get(e), "\t", json.get(e), "\n"]
  pure def encode(events: List[int]): List[str] =
    events.foldl(header, (f, e) => f.concat(frame(e)))

  // The first append writes the header and the frame in one write.
  pure def bytes(file: List[str], e: int): List[str] =
    (if (file == []) header else []).concat(frame(e))

  // Zero means the data is not a JSON event.
  pure def decode(data: List[str]): int =
    EVENTS.fold(0, (found, e) => if (data == [json.get(e)]) e else found)

  pure def checksum(data: List[str]): str =
    if (decode(data) == 0) "#?" else crc.get(decode(data))

  // Split a complete row at the first tab. A row without a tab is never framed.
  pure def split(row: List[str]): { sum: List[str], data: List[str], tab: bool } =
    row.foldl({ sum: [], data: [], tab: false }, (a, b) =>
      if (a.tab) { ...a, data: a.data.append(b) }
      else if (b == "\t") { ...a, tab: true }
      else { ...a, sum: a.sum.append(b) })

  pure def framed(row: List[str]): bool =
    split(row).tab and split(row).sum == [checksum(split(row).data)]

  // Journal::open, and journal:load with the sheet's recover. A short or wrong
  // header or a bad complete frame fails closed. Only an unfinished last frame,
  // with no newline, is cut. Rust checks each row's checksum and JSON before it
  // cuts. The sheet checks every checksum, cuts, then decodes the JSON.
  pure def recover(file: List[str], reader: Reader): Recovery = {
    val refused = { ok: false, events: [], kept: file }
    if (file == []) { ok: true, events: [], kept: [] }
    else if (file.length() < header.length() or file.slice(0, header.length()) != header) refused
    else {
      val body = file.slice(header.length(), file.length())
      val read = body.foldl({ rows: [], row: [] }, (a, b) =>
        if (b == "\n") { rows: a.rows.append(a.row), row: [] }
        else { ...a, row: a.row.append(b) })
      val events = read.rows.foldl([], (es, row) => es.append(decode(split(row).data)))
      val cut = file.slice(0, file.length() - read.row.length())
      if (read.rows.select(row => not(framed(row))) != []) refused
      else if (events.select(e => e == 0) != [])
        { ...refused, kept: if (reader == Sheet) cut else file }
      else { ok: true, events: events, kept: cut }
    }
  }

  pure def writer(s: State, p: int): Writer = s.writers.get(p)

  // try_lock refuses while another process holds the file. A failed open
  // releases the lock and keeps whatever file the reader left.
  pure def open(s: State, p: int, r: Recovery): Step =
    if (s.holder != 0) { seen: Busy, next: s }
    else if (not(r.ok)) { seen: Refused, next: { ...s, file: r.kept } }
    else {
      seen: Opened,
      next: { ...s, file: r.kept, holder: p, paper: r.events, settled: true,
        writers: s.writers.set(p, { open: true, failed: false, events: r.events }) }
    }

  // A write keeps any prefix of its bytes. Without a sync the writer refuses
  // further commits until a process reopens the file.
  pure def write(s: State, p: int, e: int, out: List[str], kept: int, synced: bool): Step = {
    val w = writer(s, p)
    {
      seen: if (synced) Appended else Torn,
      next: { ...s,
        file: s.file.concat(out.slice(0, kept)),
        committed: if (kept == out.length()) s.committed.append(e) else s.committed,
        settled: false,
        writers: s.writers.set(p,
          if (synced) { ...w, events: w.events.append(e) } else { ...w, failed: true }) }
    }
  }

  pure def canWrite(s: State, p: int): bool =
    writer(s, p).open and not(writer(s, p).failed) and s.committed.length() < LIMIT

  // Damage a complete header or frame while no process holds the file.
  pure def damage(s: State, f: Fault, i: int): State = {
    val at = header.length() + 4 * i
    val other = if (s.committed.length() > i) 3 - s.committed[i] else 0
    val file =
      if (f == BadHeader) s.file.replaceAt(i, "?")
      else if (f == BadChecksum) s.file.replaceAt(at, crc.get(other))
      else if (f == BadData) s.file.replaceAt(at + 2, json.get(other))
      else if (f == BadEvent) s.file.replaceAt(at, "#?").replaceAt(at + 2, "{}")
      else s.file.replaceAt(at + 1, "?")
    { ...s, file: file, fault: f, settled: false }
  }

  pure def canDamage(s: State, f: Fault, i: int): bool = and {
    s.holder == 0, s.fault == Intact, f != Intact,
    s.file.length() >= header.length(),
    if (f == BadHeader) i < header.length() else i < s.committed.length()
  }

  action record(op: TraceOp, r: Step): bool = all {
    before' = state, state' = r.next, seen' = r.seen, traceOp' = op
  }

  action openFile(p: int, reader: Reader): bool = all {
    not(writer(state, p).open),
    record(OpenFile({ p: p, reader: reader }), open(state, p, recover(state.file, reader)))
  }

  action commit(p: int, e: int): bool = {
    val out = bytes(state.file, e)
    all {
      canWrite(state, p),
      record(Commit({ p: p, e: e }), write(state, p, e, out, out.length(), true))
    }
  }

  // Covers a crash mid-write and a full write whose sync fails.
  action tear(p: int, e: int, kept: int): bool = all {
    canWrite(state, p),
    kept <= bytes(state.file, e).length(),
    record(Tear({ p: p, e: e, kept: kept }), write(state, p, e, bytes(state.file, e), kept, false))
  }

  action close(p: int): bool = all {
    writer(state, p).open,
    record(Close({ p: p }), { seen: Closed, next: { ...state, writers: state.writers.set(p, closed),
      holder: if (state.holder == p) 0 else state.holder } })
  }

  action corrupt(f: Fault, i: int): bool = all {
    canDamage(state, f, i),
    record(Corrupt({ f: f, i: i }), { seen: Damaged, next: damage(state, f, i) })
  }

  action opens = {
    nondet p = PROCS.oneOf()
    nondet reader = Set(Rust, Sheet).oneOf()
    openFile(p, reader)
  }

  action writes = {
    nondet p = PROCS.oneOf()
    nondet e = EVENTS.oneOf()
    nondet kept = 0.to(header.length() + 4).oneOf()
    any { commit(p, e), tear(p, e, kept) }
  }

  action others = {
    nondet p = PROCS.oneOf()
    nondet f = Set(BadHeader, BadChecksum, BadData, BadEvent, NoTab).oneOf()
    nondet i = 0.to(LIMIT - 1).oneOf()
    any { close(p), corrupt(f, i) }
  }

  action step = any { opens, writes, others }

  pure def partialHeader(file: List[str]): bool =
    file != [] and file.length() < header.length() and file == header.slice(0, file.length())

  val file = state.file
  val committed = state.committed

  // A successful open recovers every committed event and keeps only their frames.
  invariant recoveredIsCommitted = seen == Opened implies
    (state.paper == committed and (file == encode(committed) or (file == [] and committed == [])))

  // Damage to a complete header or frame always fails closed. A refusing reader
  // may cut an unfinished tail but never a complete frame.
  invariant damageNeverDropped = and {
    seen == Opened implies state.fault == Intact,
    seen == Refused implies and {
      file == before.file.slice(0, file.length()),
      before.file.slice(file.length(), before.file.length()).select(b => b == "\n") == []
    }
  }

  // Recovery is idempotent, so a second open with no write between finds the same paper.
  invariant reopenSame = and {
    Set(Rust, Sheet).forall(r => recover(recover(file, r).kept, r) == recover(file, r)),
    (seen == Opened and before.settled) implies (file == before.file and state.paper == before.paper)
  }

  // Only real damage or a torn first header stops an open.
  invariant failsOnlyOnDamage = seen == Refused implies
    (state.fault != Intact or partialHeader(file))

  // A writer that can still commit holds the lock and sees every committed event.
  invariant writerSeesCommitted = PROCS.forall(p =>
    (writer(state, p).open and not(writer(state, p).failed)) implies
      (state.holder == p and writer(state, p).events == committed))

  val recoveryResult = Set(Opened, Busy, Refused).contains(seen)

  temporal recoveryAlwaysEnds =
    opens.weakFair(Set(seen)) implies
      always(not(recoveryResult) implies eventually(recoveryResult))
}
