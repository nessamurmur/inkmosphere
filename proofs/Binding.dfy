// A single reserved share during one plugin lifetime. Attempt numbers
// stand for distinct submission identities. Time is in milliseconds.
datatype Binding = Binding(owner: nat, expires: nat, attempt: nat, active: bool)
datatype Reply = Reply(attempt: nat, success: bool)

predicate MayUse(b: Binding, chat: nat, now: nat) {
  b.active && b.owner == chat && now < b.expires
}

// Marker zero denotes a regular chat turn, never a paper attachment.
// Positive numbers distinguish the plugin's fresh, unguessable markers.
predicate OfferReference(b: Binding, chat: nat, now: nat, marker: nat, readTool: bool) {
  MayUse(b, chat, now) && marker != 0 && marker == b.attempt && readTool
}

lemma ReferenceNeedsMatchingTurn(b: Binding, chat: nat, now: nat, marker: nat, readTool: bool)
  ensures (!readTool || marker == 0 || marker != b.attempt || chat != b.owner ||
           now >= b.expires || !b.active) ==> !OfferReference(b, chat, now, marker, readTool)
  ensures b.active && b.attempt != 0 && now < b.expires ==>
          OfferReference(b, b.owner, now, b.attempt, true)
{}

function Submit(b: Binding, chat: nat, now: nat): Binding {
  if chat == b.owner && now < b.expires
  then b.(attempt := b.attempt + 1, active := true) else b
}

function Settle(b: Binding, r: Reply): Binding {
  if !r.success && r.attempt == b.attempt then b.(active := false) else b
}

lemma FreshTurnRetiresReference(b: Binding, now: nat, next: nat)
  requires now < b.expires
  ensures !OfferReference(Submit(b, b.owner, now), b.owner, next, b.attempt, true)
{}

function Replies(b: Binding, replies: seq<Reply>): Binding
  decreases |replies|
{
  if |replies| == 0 then b else Replies(Settle(b,replies[0]), replies[1..])
}

lemma SameChatAndExpiry(b: Binding, caller: nat, other: nat, now: nat, result: Reply)
  ensures Submit(b,caller,now).expires == b.expires
  ensures Submit(b,caller,now).owner == b.owner
  ensures caller != b.owner || now >= b.expires ==> Submit(b,caller,now) == b
  ensures other != b.owner || now >= b.expires ==>
          !MayUse(Settle(Submit(b,caller,now),result),other,now)
{}

lemma LatestAttemptOwnsTools(b: Binding, replies: seq<Reply>)
  ensures Replies(b,replies).attempt == b.attempt
  ensures Replies(b,replies).expires == b.expires && Replies(b,replies).owner == b.owner
  ensures Replies(b,replies).active == (b.active && Reply(b.attempt,false) !in replies)
  decreases |replies|
{
  if |replies| > 0 {
    LatestAttemptOwnsTools(Settle(b,replies[0]),replies[1..]);
  }
}

lemma EarlierFailureCannotRevokeRetry(b: Binding, now: nat, replies: seq<Reply>)
  requires now < b.expires && Reply(b.attempt+1,false) !in replies
  ensures MayUse(Replies(Submit(b,b.owner,now),replies), b.owner, now)
{
  LatestAttemptOwnsTools(Submit(b,b.owner,now), replies);
}
