export const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1])

// Locate a hand-drawn tip that the pen visited twice, with one wing on
// each side of the shaft. Project onto the shaft so vertical arrows work.
export function arrow(points) {
  if(points.length<5)return null
  const origin=points[0], end=points.at(-1)
  let i=1,span=0
  for(let n=1;n<points.length-3;n++){
    const d=distance(origin,points[n])
    if(d>span){span=d;i=n}
  }
  if(span<18||distance(end,origin)<span*.45)return null
  const tip=points[i]
  // The tip follows the last part of a bend, not the chord of the curve.
  let j=i-1
  while(j>0&&distance(tip,points[j])<span*.22)j--
  const [x0,y0]=points[j], last=distance(tip,points[j])
  if(!last)return null
  const dx=(tip[0]-x0)/last,dy=(tip[1]-y0)/last
  const side=([x,y])=>(x-tip[0])*dy-(y-tip[1])*dx
  const back=([x,y])=>(tip[0]-x)*dx+(tip[1]-y)*dy
  if(Math.abs(side(end))<2||back(end)<2||distance(tip,end)>span*.48)return null
  let wing=false, retraced=false
  for(let n=i+1;n<points.length-1;n++){
    const p=points[n]
    if(distance(tip,p)>span*.48)return null
    if(back(p)>2&&side(p)*side(end)<-4)wing=true
    if(wing&&distance(p,tip)<Math.max(3,span*.045))retraced=true
  }
  return retraced ? points.slice(0,i+1) : null
}

export function path(c,p,color="#202d3b",width=3.5) {
  if(!p.length)return
  c.strokeStyle=color;c.lineWidth=width;c.beginPath();c.moveTo(...p[0])
  if(p.length===1)c.lineTo(p[0][0]+.01,p[0][1])
  for(let i=1;i<p.length;i++)c.lineTo(...p[i])
  c.stroke()
}

export function travel(c,points,progress,reveal=false) {
  let total=0
  for(let i=1;i<points.length;i++)total+=distance(points[i-1],points[i])
  if(!total)return
  const run=Math.min(1,Math.max(0,progress))
  let remaining=total*run
  const trail=[points[0]]
  if(!reveal)path(c,points,"#b5c9c6")
  for(let i=1;i<points.length;i++){
    const a=points[i-1],b=points[i],len=distance(a,b)
    if(!len)continue
    if(remaining>len&&i<points.length-1){trail.push(b);remaining-=len;continue}
    const dx=(b[0]-a[0])/len,dy=(b[1]-a[1])/len
    const tip=[a[0]+dx*remaining,a[1]+dy*remaining]
    path(c,[...trail,tip])
    if(!reveal){
      const l=Math.min(18,total*.22,total*run)
      const wing=sign=>[tip[0]-dx*l+sign*dy*l*.6,tip[1]-dy*l-sign*dx*l*.6]
      path(c,[wing(1),tip,wing(-1)],"#0d756c",4.5)
    }
    return
  }
}
