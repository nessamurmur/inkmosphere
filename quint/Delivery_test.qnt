module Delivery_test {
  import Delivery.* from "./Delivery"
  observation sent = response.prompt > 0
  observation replaced = last.kind == "offer" and response.cancel > 0
  observation late = before.id > 0 and before.id != last.id and last.kind == "claim"
  observation expired = last.kind == "expire" and before.id > 0
  observation confirmed = response.status == "queued"
  observation ambiguous = response.status == "uncertain"

  run replacementTest = init.then(offer).then(offer).expect(replaced)
    .then(receive(event("claim", 1))).expect(late and response.prompt == 0)
    .then(receive(event("claim", 2))).expect(sent)
    .then(receive(event("claim", 2))).expect(response.prompt == 0)
    .then(receive(event("queued", 2))).expect(confirmed)
    .then(receive(event("unavailable", 2))).expect(link == before)
  run timeoutTest = init.then(offer)
    .then(receive(event("expire", 0))).expect(expired)
    .then(receive(event("claim", 1))).expect(response.prompt == 0)
  run uncertainTest = init.then(offer).then(receive(event("claim", 1)))
    .then(receive(event("uncertain", 1))).expect(ambiguous)
    .then(receive(event("claim", 1))).expect(response.prompt == 0)
}
