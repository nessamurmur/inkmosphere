// Compare the speech copy, phonemes and exact input tensor against 119eba2.
// No microphone or network is used. Dictionary files are the pinned build inputs.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {resolve} from "node:path"
import {pathToFileURL} from "node:url"
import "../../portable/tests/runtime.mjs"
import {service} from "../../portable/web/runtime.js"

const {spokenText,pronounce} = await import(pathToFileURL(resolve(process.argv[2],"portable/english.js")))
const json = name=>JSON.parse(readFileSync(resolve(process.argv[3],name+".json")))
const words=json("cmu_misaki_us"), vocab=json("vocab")
const read=service("paper_english")
read({op:"load",words,vocab})
Object.assign(words,{
  inkmosphere:"ˈɪŋkməsfˌɪɹ",opencode:"ˈOpən kˈOd",datastore:"dˈAtə stˌɔɹ",
  to:"tə",and:"ənd",of:"əv"
})
let seed=891248, cases=0, rejected=0
const next=n=>{
  seed ^= seed << 13; seed ^= seed >>> 17; seed ^= seed << 5
  return (seed>>>0)%n
}
const pick=a=>a[next(a.length)]
function check(text) {
  const {text:copy}=read({op:"spoken",text})
  assert.equal(copy,spokenText(text),text)
  const clean=copy.normalize("NFKD").replace(/\p{M}/gu,"")
  const request=()=>read({op:"pronounce",clean})
  let phones
  try { phones=pronounce(text,words) } catch {}
  const ids=[0,...Array.from(phones||"",c=>vocab[c]),10,0]
  if (!phones || ids.length>510 || ids.some(n=>n===undefined)) {
    assert.throws(request,Error)
    rejected++
    return
  }
  const got=request()
  assert.equal(got.text,phones,text)
  assert.deepEqual(got.ids,ids,text)
  assert.equal(got.style,(ids.length-1)*256)
  cases++
}
for (const s of ["", "你好。", "Retry −0.001s", "CPU: 128x4×32", "001", "x".repeat(200),
  "After three retries, should the worker send the failure back to the API?", "Inkmosphere 0.3.0"]) check(s)
const tokens=["API","CC","’s","rétry","what’s","Inkmosphere","OpenCode","nodeJS","worker","and","datastore",
  "2.5.3","why","show","to","&","words","/","+","#3","=","@x","_","100%","−0.25s","ms","three","?",",","4×"]
for (let i=0;i<10000;i++) {
  const n=1+next(12)
  let phrase=""
  for (let k=0;k<n;k++) {
    if(next(3))phrase+=pick(tokens)
    else phrase+=pick(["−","-","","0",""])+next(pick([2,10,100,1000,1000000,2000000]))+
      pick(["x","×","x2","X7","ms","s",".1"," .2.3"," ms",""])
    phrase+=pick([" ", " ", ", ", "", "\t", ". "])
  }
  check(phrase)
}
assert(cases>9800)
read.close()
console.log("PASS",cases,"matched speech texts, phonemes, model input IDs and style offsets,",rejected,"unavailable")
