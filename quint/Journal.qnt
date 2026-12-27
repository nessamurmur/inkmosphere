module Journal {
  type Fault = Intact | BadHeader | BadChecksum | BadData | BadEvent | NoTab
  type Reader = Rust | Sheet
  type Name = Held | Missing | Replaced(List[str])
  type Writer = { open: bool, failed: bool, events: List[int] }
  type State = {
    file: List[str], holder: int, writers: int -> Writer,
    committed: List[int], paper: List[int], settled: bool, fault: Fault, name: Name
  }
  type Seen = Start | Opened | Busy | Refused | Appended | Torn | Closed | Damaged | Changed | Moved
  type Recovery = { ok: bool, events: List[int], kept: List[str] }
  type Step = { seen: Seen, next: State }
  type TraceOp =
    | Init
    | OpenFile({ p: int, reader: Reader })
    | Commit({ p: int, e: int })
    | Tear({ p: int, e: int, kept: int })
    | Close({ p: int })
    | Corrupt({ f: Fault, i: int })
    | Move
    | Replace
    | Overtake({ p: int, e: int })

  var state: State
  var before: State
  var seen: Seen
  var traceOp: TraceOp

  pure val PROCS = Set(1, 2)
  pure val EVENTS = Set(1, 2)
  pure val LIMIT = 3
  pure val header = ["Digital Paper", " 1\t"]
  pure val json = Map(1 -> "{1}", 2 -> "{2}")
  pure val crc = Map(1 -> "#1", 2 -> "#2")
  pure val closed: Writer = { open: false, failed: false, events: [] }
  pure val blank: State = {
    file: [], holder: 0, writers: PROCS.mapBy(_ => closed),
    committed: [], paper: [], settled: false, fault: Intact, name: Held
  }

  action init = all { state' = blank, before' = blank, seen' = Start, traceOp' = Init }

  pure def frame(e: int): List[str] = [crc.get(e), "\t", json.get(e), "\n"]
  pure def encode(events: List[int]): List[str] =
    events.foldl(header, (f, e) => f.concat(frame(e)))

  pure def bytes(file: List[str], e: int): List[str] =
    (if (file == []) header else []).concat(frame(e))

  pure def decode(data: List[str]): int =
    EVENTS.fold(0, (found, e) => if (data == [json.get(e)]) e else found)

  pure def checksum(data: List[str]): str =
    if (decode(data) == 0) "#?" else crc.get(decode(data))

  pure def split(row: List[str]): { sum: List[str], data: List[str], tab: bool } =
    row.foldl({ sum: [], data: [], tab: false }, (a, b) =>
      if (a.tab) { ...a, data: a.data.append(b) }
      else if (b == "\t") { ...a, tab: true }
      else { ...a, sum: a.sum.append(b) })

  pure def framed(row: List[str]): bool =
    split(row).tab and split(row).sum == [checksum(split(row).data)]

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

  pure def atPath(s: State): List[str] =
    match s.name {
      | Held => s.file
      | Missing => []
      | Replaced(copy) => copy
    }

  pure def replaced(s: State): bool = s.name != Held and s.name != Missing

  pure def release(s: State): State = {
    val left = { ...s, name: Held, holder: 0, writers: s.writers.set(s.holder, closed) }
    if (replaced(s)) { ...left, file: atPath(s), committed: recover(atPath(s), Rust).events } else left
  }

  pure def open(s: State, p: int, r: Recovery): Step =
    if (s.holder != 0) { seen: Busy, next: s }
    else if (not(r.ok)) { seen: Refused, next: { ...s, file: r.kept } }
    else {
      seen: Opened,
      next: { ...s, file: r.kept, holder: p, paper: r.events, settled: true,
        writers: s.writers.set(p, { open: true, failed: false, events: r.events }) }
    }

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

  pure def save(s: State, p: int, e: int, out: List[str]): Step =
    if (replaced(s))
      { seen: Changed, next: { ...s, writers: s.writers.set(p, { ...writer(s, p), failed: true }) } }
    else write(s, p, e, out, out.length(), true)

  pure def canMove(s: State): bool = and {
    s.holder != 0, not(writer(s, s.holder).failed), not(replaced(s))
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
    record(OpenFile({ p: p, reader: reader }), {
      val s = if (replaced(state)) release(state) else state
      open(s, p, recover(s.file, reader))
    })
  }

  action commit(p: int, e: int): bool = {
    val out = bytes(state.file, e)
    all {
      canWrite(state, p),
      record(Commit({ p: p, e: e }), save(state, p, e, out))
    }
  }

  action tear(p: int, e: int, kept: int): bool = all {
    canWrite(state, p),
    not(replaced(state)),
    kept <= bytes(state.file, e).length(),
    record(Tear({ p: p, e: e, kept: kept }), write(state, p, e, bytes(state.file, e), kept, false))
  }

  action close(p: int): bool = all {
    writer(state, p).open,
    record(Close({ p: p }), { seen: Closed, next: if (state.holder == p) release(state)
      else { ...state, writers: state.writers.set(p, closed) } })
  }

  action corrupt(f: Fault, i: int): bool = all {
    canDamage(state, f, i),
    record(Corrupt({ f: f, i: i }), { seen: Damaged, next: damage(state, f, i) })
  }

  action move = all {
    canMove(state),
    state.name == Held,
    record(Move, { seen: Moved, next: { ...state, name: Missing } })
  }

  action replace = all {
    canMove(state),
    record(Replace, { seen: Moved, next: { ...state, name: Replaced(state.file) } })
  }

  action overtake(p: int, e: int): bool = {
    val saved = save(state, p, e, bytes(state.file, e))
    all {
      canWrite(state, p),
      state.name == Held,
      record(Overtake({ p: p, e: e }), { ...saved, next: { ...saved.next, name: Replaced(state.file) } })
    }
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
    any { commit(p, e), overtake(p, e), tear(p, e, kept) }
  }

  action others = {
    nondet p = PROCS.oneOf()
    nondet f = Set(BadHeader, BadChecksum, BadData, BadEvent, NoTab).oneOf()
    nondet i = 0.to(LIMIT - 1).oneOf()
    any { close(p), corrupt(f, i), move, replace }
  }

  action step = any { opens, writes, others }

  pure def partialHeader(file: List[str]): bool =
    file != [] and file.length() < header.length() and file == header.slice(0, file.length())

  val file = state.file
  val committed = state.committed

  invariant recoveredIsCommitted = seen == Opened implies
    (state.paper == committed and (file == encode(committed) or (file == [] and committed == [])))

  invariant damageNeverDropped = and {
    seen == Opened implies state.fault == Intact,
    seen == Refused implies and {
      file == before.file.slice(0, file.length()),
      before.file.slice(file.length(), before.file.length()).select(b => b == "\n") == []
    }
  }

  invariant reopenSame = and {
    Set(Rust, Sheet).forall(r => recover(recover(file, r).kept, r) == recover(file, r)),
    (seen == Opened and before.settled) implies (file == before.file and state.paper == before.paper)
  }

  invariant failsOnlyOnDamage = seen == Refused implies
    (state.fault != Intact or partialHeader(file))

  invariant acknowledgedIsReadable = match traceOp {
    | Commit(_) => (seen == Appended and state.name != Missing) implies
        recover(atPath(state), Rust).events == committed
    | _ => true
  }

  invariant onlyAnotherFileRefuses = seen == Changed implies (replaced(before) and file == before.file)

  invariant writerSeesCommitted = PROCS.forall(p =>
    (writer(state, p).open and not(writer(state, p).failed)) implies
      (state.holder == p and writer(state, p).events == committed))

  val recoveryResult = Set(Opened, Busy, Refused).contains(seen)

  temporal recoveryAlwaysEnds =
    opens.weakFair(Set(seen)) implies
      always(not(recoveryResult) implies eventually(recoveryResult))
}
