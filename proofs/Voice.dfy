// Model of a ready sheet. A positive note names the capture that produced
// it. A send is an explicit request to share, not confirmation of delivery.
datatype Phase = Idle | Recording | Decoding
datatype Input = Start | Stop | Cancel | Blur | ChangeScope | Share |
                 Complete(job: nat, success: bool)
datatype Voice = Voice(phase: Phase, ticket: nat, note: nat, sends: nat)

function Listen(s: Voice, input: Input): Voice {
  match input
    case Start => if s.phase.Idle? then Voice(Recording, s.ticket + 1, 0, s.sends) else s
    case Stop => if s.phase.Recording? then s.(phase := Decoding) else s
    case Cancel => s.(phase := Idle, ticket := s.ticket + 1)
    case Blur => s.(phase := Idle, ticket := s.ticket + 1)
    case ChangeScope => Voice(Idle, s.ticket + 1, 0, s.sends)
    case Share => if s.phase.Idle? then s.(sends := s.sends + 1) else s
    case Complete(job, success) =>
      if s.phase.Decoding? && s.ticket == job
      then s.(phase := Idle, note := if success then job else 0)
      else s
}

predicate Consistent(s: Voice) {
  s.note <= s.ticket && (!s.phase.Idle? ==> s.note == 0 && s.ticket > 0)
}

lemma PreservesVoice(s: Voice, input: Input)
  requires Consistent(s)
  ensures Consistent(Listen(s, input))
  ensures Listen(s, input).ticket >= s.ticket
  ensures Listen(s, input).sends ==
          s.sends + (if input.Share? && s.phase.Idle? then 1 else 0)
  ensures !s.phase.Idle? && input.Share? ==> Listen(s, input) == s
  ensures input.ChangeScope? ==> Listen(s, input).note == 0
{}

function RunVoice(s: Voice, trace: seq<Input>): Voice
  decreases |trace|
{
  if |trace| == 0 then s else RunVoice(Listen(s, trace[0]), trace[1..])
}

lemma NoImplicitSharing(s: Voice, trace: seq<Input>)
  requires Consistent(s)
  requires Share !in trace
  ensures RunVoice(s, trace).sends == s.sends
  ensures Consistent(RunVoice(s, trace))
  decreases |trace|
{
  if |trace| > 0 {
    PreservesVoice(s, trace[0]);
    NoImplicitSharing(Listen(s, trace[0]), trace[1..]);
  }
}

lemma OldResultIgnored(s: Voice, job: nat, success: bool, trace: seq<Input>)
  requires Consistent(s) && s.ticket > job
  ensures var later := RunVoice(s, trace); Listen(later, Complete(job, success)) == later
  decreases |trace|
{
  if |trace| > 0 {
    PreservesVoice(s, trace[0]);
    OldResultIgnored(Listen(s, trace[0]), job, success, trace[1..]);
  }
}

lemma CancellationInvalidatesCapture(s: Voice, interrupt: Input, trace: seq<Input>, ok: bool)
  requires Consistent(s) && !s.phase.Idle?
  requires interrupt.Cancel? || interrupt.Blur? || interrupt.ChangeScope?
  ensures var stopped := Listen(s, interrupt);
          stopped.phase.Idle? && stopped.note == 0 &&
          Listen(RunVoice(stopped, trace), Complete(s.ticket, ok)) == RunVoice(stopped, trace)
{
  PreservesVoice(s, interrupt);
  OldResultIgnored(Listen(s, interrupt), s.ticket, ok, trace);
}
