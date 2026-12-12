import test from "node:test"
import assert from "node:assert/strict"
import {setImmediate as settle} from "node:timers/promises"
import {permutations} from "@hegeldev/hegel/generators"
import {request, setup} from "../../tests/opencode-fixture.mjs"
import {cases,int,pick,withDafny} from "./driver.mjs"

const share = "11111111-2222-4333-a444-555555555555"
const tools = ["inkmosphere_read_sheet","inkmosphere_read_ink","inkmosphere_propose_edit","inkmosphere_propose_ink"]

test("Hegel checks OpenCode prompt races, expiration and cross-chat attempts against Dafny", async t => {
  let now = 0
  t.mock.method(Date,"now",()=>now)
  await withDafny(oracle => cases(7107,async tc => {
    now = 0
    const attempts = int(tc,2,7)
    const owner = pick(tc,["first","second","third"])
    const other = owner === "first" ? "second" : "first"
    const succeed = Array.from({length:attempts},()=>Boolean(int(tc,0,1)))
    const order = tc.draw(permutations(succeed.map((_,i)=>i)))
    const age = pick(tc,[299999,300000,int(tc,0,600000)])
    const expected = await oracle("binding",succeed,order,age)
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
    function check([mine,theirs]) {
      assert.equal(theirs, false)
      for (const tool of tools) {
        assert.throws(()=>use(other,share,tool),/No matching share/)
        if (mine) use(owner,share,tool)
        else assert.throws(()=>use(owner,share,tool),/No matching share/)
      }
    }
    for (const [step,i] of order.entries()) {
      await assert.rejects(paste(other,request(share)),/another chat/)
      if (succeed[i]) replies[i].resolve()
      else replies[i].reject(new Error("offline"))
      assert.equal(await outcomes[i],succeed[i])
      check(expected[step])
    }
    // A late failure from an earlier prompt must not revoke a confirmed retry.
    if (succeed.at(-1)) tc.event("last attempt succeeded")
    assert.equal(expected.at(-2)[0],succeed.at(-1))
    now = age
    if (age >= 300000) tc.event("expired")
    check(expected.at(-1))
    close()
    assert.throws(()=>use(owner,share),/No matching share/)
  }))
})
