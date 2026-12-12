// A review is a separate gesture over an existing preview. Track the two
// legs of a check mark relative to the contact's start, in CSS pixels.
export function mark(){
  return {right:0,bottom:0,corner:false,possible:true,left:true}
}

export function trace(m,x,y){
  m.left &&= x<=12 && Math.abs(y)<=32
  m.possible &&= x>=m.right-16 && y<=104 &&
    (m.corner || (x<=96 && y>=m.bottom-16))
  m.corner ||= x>=36 && x<=96 && y>=40 && y<=96 && Math.abs(x-y)<=28
  m.right=Math.max(x,m.right)
  m.bottom=Math.max(y,m.bottom)
}

export function verdict(m,x,y){
  if(m.possible && m.corner && x>=152 && y<=-48)return "keep"
  if(m.left && x<=-96)return "discard"
  return ""
}
