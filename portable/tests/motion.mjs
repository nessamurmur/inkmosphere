import "./runtime.mjs"
import {service} from "../web/runtime.js"
import {drawPath} from "../web/motion.js"

const render = service("paper_motion")
const screens = points => points.map(([x,y])=>({x,y}))

export function arrow(points) {
  const drawn = render({op:"arrow",points:screens(points)})
  if (!drawn) return null
  return drawn.reversed ? points.slice(drawn.pivot).reverse() : points.slice(0,drawn.pivot+1)
}

export function travel(context,points,progress,reveal=false) {
  const frame = render({op:"frame",points:screens(points),progress,reveal})
  for (const line of frame) drawPath(context,line)
}
