import assert from "node:assert/strict"
import {spawn} from "node:child_process"
import {createInterface} from "node:readline"
import {readFileSync} from "node:fs"
import {testAsync} from "@hegeldev/hegel"
import * as gs from "@hegeldev/hegel/generators"

export const int = (tc, minValue, maxValue) => tc.draw(gs.integers({minValue, maxValue}))
export const pick = (tc, choices) => choices[int(tc, 0, choices.length - 1)]
export const wasm = () => readFileSync(process.env.INK_WASM ??
  new URL("../../portable/host/assets/paper.wasm", import.meta.url), "base64")

export async function cases(seed, check) {
  let count = 0
  await testAsync(async tc => {
    await check(tc)
    count++
  }, {testCases:500, seed:Number(process.env.INK_SEED ?? seed), showStatistics:true})
  assert.ok(count >= 500, `only ${count} generated cases (${seed})`)
}

// One interpreter per suite, fresh document/model per request. Fail if the
// subprocess disappears or the line protocol goes out of step.
export async function withOracle(command, args, test) {
  const child = spawn(command, args, {stdio:["pipe","pipe","inherit"]})
  const done = new Promise((resolve,reject) => {
    child.once("error",reject)
    child.once("close",resolve)
  })
  const replies = createInterface({input:child.stdout})[Symbol.asyncIterator]()
  try {
    await test(async (...request) => {
      child.stdin.write(JSON.stringify(request)+"\n")
      const {value, done} = await replies.next()
      assert.equal(done, false, command+" oracle stopped responding")
      return JSON.parse(value)
    })
  } finally {
    child.stdin.end()
    assert.equal(await done, 0, command+" oracle failed")
  }
}

export const withDafny = test => withOracle("python3", [
  "-B", "proofs/hegel/reference.py", process.env.INK_DAFNY
], test)

export const frontend = process.env.INK_QUINT === "1" ? "Quint" : "Dafny"

export async function withFrontend(test) {
  if (frontend === "Dafny") return withDafny(test)
  const {operations} = await import("./quint.mjs")
  return test((name, ...args) => operations[name](...args))
}
