module Journal_test {
  import Journal.* from "./Journal"

  observation appended = seen == Appended
  observation wroteHeader = appended and before.file == [] and file == encode(committed)
  observation tornHeader = seen == Torn and partialHeader(file)
  observation tornTail = seen == Torn and committed == before.committed and
    file.length() > before.file.length() and before.file != []
  observation syncFailed = seen == Torn and committed != before.committed
  observation truncated = seen == Opened and file.length() < before.file.length()
  observation badChecksum = seen == Refused and state.fault == BadChecksum
  observation badData = seen == Refused and state.fault == BadData
  observation missingTab = seen == Refused and state.fault == NoTab
  observation badEvent = seen == Refused and state.fault == BadEvent
  observation sheetCutBeforeRefusing = badEvent and file != before.file
  observation badHeader = seen == Refused and state.fault == BadHeader
  observation partialHeaderRefused = seen == Refused and partialHeader(file)
  observation lockRefused = seen == Busy
  observation lockedByFailedWriter = lockRefused and writer(state, state.holder).failed
  observation reopened = seen == Opened and before.settled and committed != []
  observation savedAfterRename = appended and state.name == Missing
  observation savedBeforeReplacement = appended and replaced(state)
  observation replacedRefused = seen == Changed
  observation replacementOpened = seen == Opened and replaced(before)

  run firstAppendTest = init
    .then(openFile(1, Rust))
    .then(commit(1, 1))
    .expect(wroteHeader and file == header.concat(frame(1)))
    .then(commit(1, 2))
    .expect(file == encode([1, 2]) and writer(state, 1).events == [1, 2])

  run tornHeaderTest = init
    .then(openFile(1, Rust))
    .then(tear(1, 1, 1))
    .expect(tornHeader and not(canWrite(state, 1)))
    .then(close(1))
    .then(openFile(2, Sheet))
    .expect(partialHeaderRefused and file == ["Digital Paper"])

  run tornTailTest = init
    .then(openFile(1, Rust))
    .then(commit(1, 2))
    .then(tear(1, 1, 3))
    .expect(tornTail and file == encode([2]).concat(["#1", "\t", "{1}"]))
    .then(close(1))
    .then(openFile(2, Sheet))
    .expect(truncated and file == encode([2]) and state.paper == [2])
    .then(close(2))
    .then(openFile(1, Rust))
    .expect(reopened and file == encode([2]))

  run tornFirstFrameTest = init
    .then(openFile(1, Rust))
    .then(tear(1, 1, 4))
    .then(close(1))
    .then(openFile(1, Rust))
    .expect(truncated and file == header)
    .then(commit(1, 2))
    .expect(file == encode([2]))

  run syncFailedTest = init
    .then(openFile(1, Rust))
    .then(tear(1, 1, 6))
    .expect(syncFailed and not(canWrite(state, 1)) and writer(state, 1).events == [])
    .then(openFile(2, Sheet))
    .expect(lockedByFailedWriter)
    .then(close(1))
    .then(openFile(2, Sheet))
    .expect(seen == Opened and state.paper == [1])

  action damaged(f: Fault, i: int, reader: Reader): bool = init
    .then(openFile(1, Rust))
    .then(commit(1, 1))
    .then(commit(1, 2))
    .then(tear(1, 1, 2))
    .then(close(1))
    .then(corrupt(f, i))
    .then(openFile(2, reader))
    .expect(seen == Refused and state.holder == 0 and
      (if (f == BadEvent and reader == Sheet) file == before.file.slice(0, 10)
       else file == before.file))

  run badChecksumTest = damaged(BadChecksum, 1, Rust)
  run badDataTest = damaged(BadData, 0, Sheet)
  run missingTabTest = damaged(NoTab, 1, Sheet)
  run badHeaderTest = damaged(BadHeader, 1, Rust)
  run badEventRustTest = damaged(BadEvent, 0, Rust)
  run badEventSheetTest = damaged(BadEvent, 1, Sheet)

  run lockTest = init
    .then(openFile(1, Rust))
    .then(openFile(2, Sheet))
    .expect(lockRefused and state.holder == 1)
    .then(close(1))
    .then(openFile(2, Sheet))
    .expect(seen == Opened and state.holder == 2)

  run renamedPaperKeepsSavingTest = init
    .then(openFile(1, Rust))
    .then(commit(1, 1))
    .then(move)
    .then(commit(1, 2))
    .expect(savedAfterRename and file == encode([1, 2]))
    .then(openFile(2, Rust))
    .expect(lockRefused)
    .then(close(1))
    .then(openFile(2, Rust))
    .expect(seen == Opened and state.paper == [1, 2])

  run replacedPaperRefusesTest = init
    .then(openFile(1, Rust))
    .then(commit(1, 1))
    .then(replace)
    .then(commit(1, 2))
    .expect(replacedRefused and file == encode([1]) and not(canWrite(state, 1)))
    .then(close(1))
    .then(openFile(1, Rust))
    .expect(seen == Opened and state.paper == [1])

  run nameCheckNarrowsButDoesNotCloseTheWindowTest = init
    .then(openFile(1, Rust))
    .then(overtake(1, 1))
    .expect(savedBeforeReplacement and committed == [1] and atPath(state) == [])
    .then(commit(1, 2))
    .expect(replacedRefused and committed == [1])
    .then(openFile(2, Rust))
    .expect(replacementOpened and state.paper == [])

  action opensRust = {
    nondet p = PROCS.oneOf()
    openFile(p, Rust)
  }

  action stepRust = any { opensRust, writes, others }

  action openWith(r: (List[str], Reader) => Recovery): bool = {
    nondet p = PROCS.oneOf()
    nondet reader = Set(Rust, Sheet).oneOf()
    all {
      not(writer(state, p).open),
      record(OpenFile({ p: p, reader: reader }), open(state, p, r(file, reader)))
    }
  }

  pure def pastFrame(f: List[str], reader: Reader): Recovery = {
    val r = recover(f, reader)
    if (r.ok and r.kept != f and r.events != [])
      { ...r, events: r.events.slice(0, r.events.length() - 1),
        kept: r.kept.slice(0, r.kept.length() - 4) }
    else r
  }

  action truncatePastFrame = any { openWith(pastFrame), writes, others }

  pure def shortCut(f: List[str], reader: Reader): Recovery = {
    val r = recover(f, reader)
    if (r.ok and r.kept != f) { ...r, kept: f.slice(0, f.length() - 1) } else r
  }

  action cutOneSymbol = any { openWith(shortCut), writes, others }

  pure def refuseCut(f: List[str], reader: Reader): Recovery = {
    val r = recover(f, reader)
    if (not(r.ok) and r.kept.length() > header.length())
      { ...r, kept: r.kept.slice(0, r.kept.length() - 1) }
    else r
  }

  action refusalCutsFrame = any { openWith(refuseCut), writes, others }

  pure def unchecked(f: List[str], reader: Reader): Recovery = {
    val fixed = range(0, f.length()).foldl([], (out, i) =>
      out.append(if (i + 2 < f.length() and f[i + 1] == "\t") checksum([f[i + 2]]) else f[i]))
    val r = recover(fixed, reader)
    { ...r, kept: f.slice(0, r.kept.length()) }
  }

  action acceptBadChecksum = any { openWith(unchecked), writes, others }

  action ignoreLock = any {
    {
      nondet p = PROCS.oneOf()
      nondet reader = Set(Rust, Sheet).oneOf()
      all { not(writer(state, p).open),
        record(OpenFile({ p: p, reader: reader }), open({ ...state, holder: 0 }, p, recover(file, reader))) }
    },
    writes, others
  }

  action headerByPaper = any {
    opens,
    {
      nondet p = PROCS.oneOf()
      nondet e = EVENTS.oneOf()
      val out = (if (writer(state, p).events == []) header else []).concat(frame(e))
      all { canWrite(state, p), record(Commit({ p: p, e: e }), write(state, p, e, out, out.length(), true)) }
    },
    writes, others
  }

  action writeAfterFailure = any {
    opens,
    {
      nondet p = PROCS.oneOf()
      nondet e = EVENTS.oneOf()
      val out = bytes(file, e)
      all {
        canWrite({ ...state, writers: state.writers.set(p, { ...writer(state, p), failed: false }) }, p),
        record(Commit({ p: p, e: e }), write(state, p, e, out, out.length(), true))
      }
    },
    writes, others
  }
  action ignoreName = any {
    opens,
    {
      nondet p = PROCS.oneOf()
      nondet e = EVENTS.oneOf()
      val out = bytes(file, e)
      all { canWrite(state, p), record(Commit({ p: p, e: e }), write(state, p, e, out, out.length(), true)) }
    },
    writes, others
  }

  action refuseRenamed = any {
    opens,
    {
      nondet p = PROCS.oneOf()
      nondet e = EVENTS.oneOf()
      all {
        canWrite(state, p),
        state.name == Missing,
        record(Commit({ p: p, e: e }), save({ ...state, name: Replaced([]) }, p, e, []))
      }
    },
    writes, others
  }
}
