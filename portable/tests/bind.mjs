// Adapt the recorded public DOM surface to the pre-port test vocabulary.
import {bind as connect} from "../web/input.js"
export function bind(canvas, paper, connected=false, shown=()=>null) {
  const ids = new WeakMap()
  let serial = 0
  function visible() {
    const preview = shown()
    if (!preview) return 0
    if (!ids.has(preview)) ids.set(preview, ++serial)
    return ids.get(preview)
  }
  const xy = p => [p.x, p.y]
  return connect(canvas, action => {
    const args = action.at ? [xy(action.at)] :
      action.origin ? [xy(action.origin), xy(action.target), action.scale] :
      "send" in action ? [action.send] : "prefer" in action ? [action.prefer] : []
    return paper[action.op](...args)
  }, connected, visible)
}
