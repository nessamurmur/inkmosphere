import test from "node:test"
import assert from "node:assert/strict"
import "./runtime.mjs"
import {service} from "../web/runtime.js"

test("the speech service loads its words, reads a technical reply and refuses a language it cannot speak",()=>{
  const reader=service("paper_english")
  reader({op:"load",words:{retry:"R"},vocab:{R:98}})
  assert.equal(reader({op:"spoken",text:"Retry 3×, wait 2s."}).text,"Retry three times, wait two seconds.")
  assert.deepEqual(reader({op:"pronounce",clean:"retry"}).ids,[0,98,10,0])
  assert.throws(()=>reader({op:"pronounce",clean:"你好"}),/English voice only/)
})
