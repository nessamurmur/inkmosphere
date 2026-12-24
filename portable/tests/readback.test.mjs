import test from "node:test"
import assert from "node:assert/strict"
import "./runtime.mjs"
import {service} from "../web/runtime.js"
const reader=service("paper_english")
const spokenText=text=>reader({op:"spoken",text}).text

test("readback preserves signs, delays and version digits from technical replies",()=>{
  for(const [text,spoken] of [
    ["Retry 3×, wait 2s.","Retry three times, wait two seconds."],
    ["Retry 1x in 1s.","Retry one time in one second."],
    ["Use -5 or 5?","Use minus five or five?"],
    ["Delay −0.25s","Delay minus zero point two five seconds"],
    ["500 ms and 1ms","five hundred milliseconds and one millisecond"],
    ["Inkmosphere 0.3.0","Inkmosphere zero point three point zero"],
    ["Code 007","Code zero zero seven"],
    ["After three retries, ask the API.","After three retries, ask the API."]
  ])assert.equal(spokenText(text),spoken)
})
