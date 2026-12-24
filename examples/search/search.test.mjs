import assert from "node:assert/strict"
import test from "node:test"
import { createSearch } from "./search.mjs"

// Resolve each lookup by hand. No timer or network decides the outcome.
function fixture() {
  const pending = []
  const updates = []
  const search = createSearch(
    query => new Promise(resolve => pending.push(() => resolve([query]))),
    matches => updates.push(matches)
  )
  return { search, pending, updates }
}

test("A late rose result cannot replace rosemary", async () => {
  const { search, pending, updates } = fixture()
  const first = search("rose")
  const last = search("rosemary")
  pending[1]()
  await last
  assert.deepEqual(updates, [["rosemary"]])
  pending[0]()
  await first
  assert.deepEqual(updates, [["rosemary"]])
})

test("A cleared search stays empty", async () => {
  const { search, pending, updates } = fixture()
  const slow = search("rose")
  await search("")
  assert.deepEqual(updates, [[]])
  pending[0]()
  await slow
  assert.deepEqual(updates, [[]])
})
