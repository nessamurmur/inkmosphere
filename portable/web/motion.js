import {service} from "./runtime.js"

let render
const screens = points => points.map(([x,y])=>({x,y}))

export function arrow(points) {
  if (!render) render = service("paper_motion")
  const index = render({op:"tip",points:screens(points)})
  return index == null ? null : points.slice(0,index+1)
}

export function path(c,p,color="#202d3b",width=3.5) {
  if(!p.length)return
  c.strokeStyle=color
  c.lineWidth=width
  c.beginPath()
  c.moveTo(...p[0])
  if(p.length===1)c.lineTo(p[0][0]+.01,p[0][1])
  for(let i=1;i<p.length;i++)c.lineTo(...p[i])
  c.stroke()
}

export function drawPath(context,line) {
  path(context,line.points.map(p=>[p.x,p.y]),line.color,line.width)
}

export function travel(context,points,progress,reveal=false) {
  if (!render) render = service("paper_motion")
  const frame = render({op:"frame",points:screens(points),progress,reveal})
  for (const line of frame) drawPath(context,line)
}
