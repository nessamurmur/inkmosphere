// The private pipe between a canvas and its launching chat. The offer has
// only an opaque ID. A prompt contains the frozen pixels and/or transcript.
// IDs are fresh. Expire denotes an observed timeout, not a reliable clock.
module Delivery {
  type Link = { id: int, phase: str }
  type Input = { kind: str, id: int }
  type Output = { link: Link, prompt: int, cancel: int, status: str }
  var link: Link
  var before: Link
  var last: Input
  var response: Output
  var issued: int
  var disclosed: Set[int]
  var count: int

  pure val idle: Link = { id: 0, phase: "idle" }
  pure def stay(s: Link): Output = { link: s, prompt: 0, cancel: 0, status: "" }
  pure def event(k: str, i: int): Input = { kind: k, id: i }
  pure val revoke = Set("cancel", "edit", "expire", "copy")
  pure val receipts = Set("claim", "queued", "unavailable", "uncertain")

  pure def deliver(s: Link, e: Input): Output = {
    val unchanged = stay(s)
    val retired = stay(idle)
    if (e.kind == "offer")
      { ...retired, link: { id: e.id, phase: "offered" }, cancel: s.id }
    else if (revoke.contains(e.kind)) { ...retired, cancel: s.id }
    else if (e.kind == "disconnect") { ...retired, status: "disconnected" }
    else if (s.id == 0 or s.id != e.id) unchanged
    else if (e.kind == "claim" and s.phase == "offered")
      { ...unchanged, link: { ...s, phase: "sending" }, prompt: e.id }
    else if (e.kind == "queued" and s.phase == "sending")
      { ...unchanged, link: { ...s, phase: "shared" }, status: "queued" }
    else if (e.kind == "uncertain" and s.phase == "sending")
      { ...retired, status: "uncertain" }
    else if (e.kind == "unavailable" and s.phase != "shared")
      { ...retired, status: "unavailable" }
    else unchanged
  }

  action init = all {
    link' = idle, before' = idle, response' = stay(idle), last' = event("init", 0),
    issued' = 0, disclosed' = Set(), count' = 0
  }
  action receive(e: Input): bool = {
    val out = deliver(link, e)
    all {
      link' = out.link, before' = link, response' = out, last' = e,
      issued' = if (e.kind == "offer") issued + 1 else issued,
      disclosed' = if (out.prompt == 0) disclosed else disclosed.union(Set(out.prompt)),
      count' = if (out.prompt == 0) count else count + 1
    }
  }
  action offer = receive(event("offer", issued + 1))
  action step = any {
    all { issued < 3, offer },
    { nondet k = revoke.union(Set("disconnect")).oneOf() receive(event(k, 0)) },
    // An unknown peer, a repeated receipt, or an older receipt can arrive at any time.
    { nondet k = receipts.oneOf()
      nondet i = 1.to(4).oneOf()
      receive(event(k, i)) }
  }

  invariant claimBeforeDisclosure =
    (response.prompt > 0) == (last.kind == "claim" and before.phase == "offered" and
      last.id == before.id) and (response.prompt == 0 or response.prompt == before.id)
  invariant neverTwice = count == disclosed.size() and count <= issued
  invariant ignoredReceipts = receipts.contains(last.kind) and
    (last.id != before.id or before.phase == "shared") implies response == stay(before)
  invariant withdrawal = revoke.contains(last.kind) implies
    (link == idle and response.cancel == before.id and response.prompt == 0)
  invariant replacement = last.kind == "offer" implies
    (link.id == issued and response.cancel == before.id and response.prompt == 0)
  invariant confirmedOnlyAfterSend = (response.status == "queued") ==
    (last.kind == "queued" and last.id == before.id and before.phase == "sending")
}
