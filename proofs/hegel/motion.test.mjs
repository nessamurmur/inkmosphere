import "../../portable/tests/runtime.mjs"
import assert from "node:assert/strict"
import test from "node:test"
import {travel} from "../../portable/web/motion.js"
import {cases,int,pick,withFrontend} from "./driver.mjs"

function render(points, progress, reveal) {
  const paths = []
  const ctx = {
    beginPath() { paths.push([]) },
    moveTo(...p) { paths.at(-1).push(p) },
    lineTo(...p) { paths.at(-1).push(p) },
    stroke() {}
  }
  travel(ctx,points,progress,reveal)
  return paths
}

function near(point, expected) {
  assert.equal(point.length,2)
  assert.ok(Math.hypot(point[0]-expected[0],point[1]-expected[1]) < 1e-7,
    "Motion disagrees with Quint "+JSON.stringify({point,expected}))
}

test("Hegel compares arrow direction and reveal distance on bent routes with Quint", async () => {
  await withFrontend(oracle => cases(7110, async tc => {
    let x = int(tc,-3900000,3900000), y = int(tc,-3900000,3900000)
    const points = [[x,y]]
    // Axis-aligned and 3-4-5 legs keep the exact joint distance representable.
    for (let n=int(tc,2,9); n>0; n--) {
      const [dx,dy] = pick(tc,[[1,0],[0,1],[3,4],[4,3]])
      const length = int(tc,1,1500)
      x += dx*length*pick(tc,[-1,1])
      y += dy*length*pick(tc,[-1,1])
      points.push([x,y])
    }
    const times = [-1,0,1,int(tc,2,1022),512,1023,1024,1536]
    const expected = await oracle("motion",points,times)
    for (const [i,time] of times.entries()) {
      const [shaft,trail,head] = render(points,time/1024,false)
      assert.deepEqual(shaft,points)
      assert.equal(head.length,3)
      head.forEach((p,j)=>near(p,expected[i][j]))
      near(trail.at(-1),expected[i][1])
      assert.deepEqual(render(points,time/1024,true),[trail])
    }
  }))
})
