// A request number stands for the identity of one local playback. It is
// independent of the share ID, so stopping and replaying the same answer
// cannot let a late completion from the prior playback start sound.
datatype Player = Player(latest:nat, active:nat, audible:bool, starts:nat)

function Silence(p:Player):Player {
  p.(active := 0, audible := false)
}

// 0 is a listen gesture, 1 is cancellation, 2 is completion of preparation,
// 3 is failure or playback ending. The job parameter belongs to the callback.
function HearStep(p:Player, event:nat, job:nat):Player {
  if event == 0 then
    if p.active > 0 then Silence(p)
    else Player(p.latest+1,p.latest+1,false,p.starts)
  else if event == 1 then Silence(p)
  else if job == 0 || p.active != job then p
  else if event == 2 && !p.audible then p.(audible := true, starts := p.starts + 1)
  else if event == 3 then Silence(p)
  else p
}

predicate ValidPlayer(p:Player) {
  p.active <= p.latest && (p.audible ==> p.active > 0)
}

lemma PlaybackValid(p:Player,e:nat,k:nat)
  requires ValidPlayer(p)
  ensures ValidPlayer(HearStep(p,e,k))
  ensures HearStep(p,e,k).latest >= p.latest
{}

lemma OnlyTheActiveAnswer(p:Player,e:nat,k:nat)
  ensures HearStep(p,e,k).starts > p.starts ==>
    e == 2 && k > 0 && p.active == k && !p.audible
  ensures HearStep(p,e,k).starts <= p.starts + 1
{}

lemma StopStaysSilent(p:Player,k:nat)
  ensures !HearStep(Silence(p),2,k).audible
  ensures HearStep(Silence(p),2,k).starts == p.starts
  ensures !HearStep(HearStep(Silence(p),0,0),2,p.latest).audible
{}

lemma ListenAgainStops(p:Player)
  requires p.active > 0
  ensures HearStep(p,0,0) == Silence(p)
{}

lemma OldPlaybackCannotInterrupt(p:Player,k:nat)
  requires p.active != k
  ensures HearStep(p,2,k) == p
  ensures HearStep(p,3,k) == p
{}
