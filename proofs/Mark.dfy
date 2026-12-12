// Review gestures over an already painted proposal. Distances are relative
// to the first contact in CSS pixels. Each contact has its own trace.
datatype CheckTrace = CheckTrace(right:int, bottom:int, turned:bool, valid:bool, left:bool)

function BeginCheck():CheckTrace { CheckTrace(0,0,false,true,true) }

predicate Bend(x:int,y:int) {
  36 <= x <= 96 && 40 <= y <= 96 && -28 <= x-y <= 28
}

function TraceCheck(p:CheckTrace, x:int, y:int):CheckTrace {
  CheckTrace(if x > p.right then x else p.right, if y > p.bottom then y else p.bottom,
             p.turned || Bend(x,y),
             p.valid && p.right <= x+16 && y <= 104 &&
               (p.turned || (x <= 96 && p.bottom <= y+16)),
             p.left && x <= 12 && -32 <= y <= 32)
}

// 0 means no decision, 1 means Keep, 2 means discard.
function EndCheck(p:CheckTrace,x:int,y:int):nat {
  var result := TraceCheck(p,x,y);
  if result.valid && result.turned && 152 <= x && y <= -48 then 1
  else if result.left && x <= -96 then 2
  else 0
}

// A positive ID denotes the same rendered object, not just the same page
// revision. A new proposal at an old revision has a distinct identity.
function ReviewMark(startId:nat, current:nat, uninterrupted:bool, elapsed:nat,
                    first:seq<nat>, last:seq<nat>):nat {
  if startId > 0 && current == startId && uninterrupted && elapsed < 1800 &&
     (|first| == 1 || |first| == 3) && first == last &&
     (forall i :: 0 <= i < |first| ==> first[i] == first[0])
  then first[0] else 0
}

lemma OnlyABendArmsTheCheck(p:CheckTrace,x:int,y:int)
  ensures !BeginCheck().turned
  ensures !p.turned && TraceCheck(p,x,y).turned ==> Bend(x,y)
  ensures !p.valid ==> !TraceCheck(p,x,y).valid
  ensures EndCheck(p,x,y) == 1 ==> p.turned && p.valid && x >= 152 && y <= -48
  ensures EndCheck(p,x,y) == 2 ==> x <= -96 && -32 <= y <= 32
  ensures EndCheck(BeginCheck(),x,y) != 1
{}

lemma NoAccidentalApproval(a:nat,b:nat,live:bool,t:nat,start:seq<nat>,end:seq<nat>)
  requires ReviewMark(a,b,live,t,start,end) == 1
  ensures a > 0 && a == b && t < 1800 && live
  ensures |start| == 1 || |start| == 3
  ensures start == end
  ensures forall i :: 0 <= i < |start| ==> start[i] == 1 && end[i] == 1
{}

lemma CanReviewTheSameMark()
  ensures EndCheck(TraceCheck(BeginCheck(),50,60),166,-62) == 1
  ensures ReviewMark(7,7,true,1100,[1,1,1],[1,1,1]) == 1
  ensures ReviewMark(7,7,true,1100,[2],[2]) == 2
  ensures ReviewMark(7,8,true,1100,[1],[1]) == 0
{}
