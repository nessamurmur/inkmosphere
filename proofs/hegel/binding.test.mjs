import test from "node:test"
import assert from "node:assert/strict"
import {setImmediate as settle} from "node:timers/promises"
import {permutations} from "@hegeldev/hegel/generators"
import {request, setup} from "../../tests/opencode-fixture.mjs"
import {cases,int,pick} from "./driver.mjs"

const share = "11111111-2222-4333-a444-555555555555"
const tools = ["inkmosphere_read_sheet","inkmosphere_read_ink","inkmosphere_propose_edit"]

test("Hegel interleaves OpenCode prompt acknowledgements, failures and cross-chat attempts", async () => {
  await cases(7107,async tc => {
    const attempts = int(tc,2,7)
    const owner = pick(tc,["first","second","third"])
    const other = owner === "first" ? "second" : "first"
    const succeed = Array.from({length:attempts},()=>Boolean(int(tc,0,1)))
    const order = tc.draw(permutations(succeed.map((_,i)=>i)))
    const replies = []
    const {paste,use,close} = await setup(({sessionID}) => {
      assert.equal(sessionID,owner)
      const pending = Promise.withResolvers()
      replies.push(pending)
      return pending.promise
    })
    const outcomes = succeed.map(() => paste(owner,request(share)).then(()=>true,()=>false))
    await settle()
    assert.equal(replies.length, attempts)
    for (const i of order) {
      await assert.rejects(paste(other,request(share)),/another chat/)
      if (succeed[i]) replies[i].resolve()
      else replies[i].reject(new Error("offline"))
      assert.equal(await outcomes[i],succeed[i])
      for (const tool of tools) assert.throws(()=>use(other,share,tool),/No matching share/)
    }
    // A late failure from an earlier prompt must not revoke a confirmed retry.
    if (succeed.at(-1)) {
      tc.event("last attempt succeeded")
      for (const tool of tools) use(owner,share,tool)
    } else {
      for (const tool of tools) assert.throws(()=>use(owner,share,tool),/No matching share/)
    }
    close()
    assert.throws(()=>use(owner,share),/No matching share/)
  })
})
