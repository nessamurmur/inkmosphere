// Cross the real Wasm/JS boundary at every reachable Answer edge.
// Simulate only the OS send, stop and completion callbacks.
import "./runtime.mjs"
import {player} from "../web/answers.js"
import {execFileSync} from "node:child_process"
import assert from "node:assert/strict"
import test from "node:test"

const graph = JSON.parse(execFileSync(process.env.INK_HISTORY || "target/blood/oracle", ["--playback"]))
assert.equal(graph.length, 335)

async function replay(os, steps) {
  const jobs = []
  let starts = 0, playing = 0
  globalThis.window = new EventTarget()
  globalThis.document = {hidden:false}

  function start(text) {
    const id = Number(text)
    assert.equal(playing, 0)
    playing = id
    ++starts
    return jobs[id-1]
  }
  if (os === "Android") {
    window.InkAndroid = {
      readBack(text, ticket) {
        const call = start(text)
        call.done = () => window.dispatchEvent(new CustomEvent("inkreadend", {
          detail:{job:ticket, warning:false}
        }))
        return true
      },
      stopReadBack() { playing = 0 }
    }
  } else {
    window.webkit = {messageHandlers:{offlineSpeech:{
      async postMessage(data) {
        if (data === "cancel") { playing = 0; return true }
        const call = start(data.read)
        return new Promise(resolve => { call.done = () => resolve(true) })
      }
    }}}
  }
  const output = player(() => new Promise((resolve, reject) => jobs.push({resolve, reject})), () => {})
  try {
    for (const step of steps) {
      const {op,job} = step
      const call = jobs[job-1]
      if (op === "listen") void output.play("sheet")
      if (op === "stop") output.stop()
      if (op === "ready") call?.resolve({text:String(job)})
      if (op === "finish" && call) {
        if (playing === job) playing = 0
        if (call.done) call.done()
        else call.reject(Error("device unavailable"))
      }
      // Allow the fetch, message-handler promise and callback to settle.
      for (let i=0; i<4; ++i) await Promise.resolve()
      assert.equal(output.playing(), step.active !== 0, os+" "+op+" "+job)
      assert.equal(playing, step.audible ? step.active : 0)
      assert.equal(jobs.length, step.latest)
      assert.equal(starts, step.starts)
    }
  } finally {
    output.close()
  }
}

for (const os of ["Android","iOS"]) {
  test(os+" speech completion and late callbacks agree with all Blood Answer transitions", async () => {
    let count = 0
    for (const {prefix, choices} of graph) {
      for (const action of choices) {
        await replay(os, [...prefix, action])
        ++count
      }
    }
    assert.equal(count, 3361)
  })
}

test("a second tap stops a private draft on the Android fallback voice", async () => {
  globalThis.window = new EventTarget()
  globalThis.document = {hidden:false}
  const calls = [], notices = []
  window.InkAndroid = {
    readBack(text, job) {
      calls.push([text,job])
      return true
    },
    stopReadBack() { calls.push("stop") }
  }
  const output = player(() => assert.fail("private read requested an answer"),
    (message,warning) => notices.push([message,warning]))
  try {
    await output.read("local")
    await output.read("local")
    assert.deepEqual(calls, [["local",1],"stop"])
    assert.equal(output.playing(),false)
    assert.deepEqual(notices.at(-1),["Voice note stopped",false])
    await output.read("local")
    for (const job of [1,2]) {
      window.dispatchEvent(new CustomEvent("inkreadend", {detail:{job,warning:true}}))
      assert.equal(output.playing(),job===1)
    }
    assert.deepEqual(notices.at(-1),["No offline voice available",true])
    assert.deepEqual(calls, [["local",1],"stop",["local",2]])
  } finally {
    output.close()
  }
})
