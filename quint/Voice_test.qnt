module Voice_test {
  import Voice.* from "./Voice"

  observation started = last == Start and before.phase == Idle and state.phase == Recording
  observation decoding = last == Stop and before.phase == Recording and state.phase == Decoding
  observation dictated = before.phase == Decoding and state.note > 0 and state.sends == before.sends
  observation armed = last == ReleaseToChat and before.phase == Recording and state.phase == ForChat
  observation sentTalk = before.phase == ForChat and state.sends > before.sends
  observation shared = last == Share and state.sends > before.sends
  observation interrupted = before.phase != Idle and state.phase == Idle and state.ticket > before.ticket
  observation ignoredLate = match last {
    | Complete(r) => r.job > 0 and r.job < before.ticket and
        Set(Decoding, ForChat).contains(before.phase) and state == before
    | _ => false
  }

  run dictateTest = init
    .then(send(Start)).expect(started)
    .then(send(Share)).expect(state.sends == 0 and state.phase == Recording)
    .then(send(Stop)).expect(decoding)
    .then(send(Complete({ job: 1, success: true }))).expect(dictated)
    .then(send(Share)).expect(shared and state.note == 1)
    .then(send(Blur)).expect(state.note == 1)
    .then(send(ChangeScope)).expect(state.note == 0)

  run releaseTest = init
    .then(send(Start))
    .then(send(ReleaseToChat)).expect(armed)
    .then(send(Complete({ job: 1, success: true }))).expect(sentTalk and state.note == 1)
    .then(send(Complete({ job: 1, success: true }))).expect(state == before and state.sends == 1)

  run interruptTest = init
    .then(send(Start))
    .then(send(ReleaseToChat))
    .then(send(Cancel)).expect(interrupted)
    .then(send(Start))
    .then(send(ReleaseToChat))
    .then(send(Complete({ job: 1, success: true }))).expect(ignoredLate)
    .then(send(Complete({ job: 3, success: false })))
    .expect(state.phase == Idle and state.note == 0 and state.sends == 0)
}
