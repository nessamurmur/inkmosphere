export function drawPath(context,{points,color,width}) {
  if(!points.length)return
  const [first]=points
  context.strokeStyle=color
  context.lineWidth=width
  context.beginPath()
  context.moveTo(first.x,first.y)
  if(points.length===1)context.lineTo(first.x+.01,first.y)
  for(let i=1;i<points.length;i++)context.lineTo(points[i].x,points[i].y)
  context.stroke()
}
