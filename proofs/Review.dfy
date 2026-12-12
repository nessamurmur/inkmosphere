include "Undo.dfy"

// A proposal authorizes neither a write nor a different target. The host
// and lasso have already bound the request to one existing line.
datatype Action = Reveal | ArrowRight | Unclear | Unsupported
datatype Offer = Offer(revision: nat, stroke: nat, action: Action)
datatype Draft = None | Preview(offer: Offer)
datatype Review = Review(page: Page, target: nat, draft: Draft)

predicate Allowed(revision: nat, target: nat, offer: Offer) {
  revision == offer.revision && target == offer.stroke &&
  (offer.action.Reveal? || offer.action.ArrowRight?)
}

function Receive(s: Review, offer: Offer): Review {
  if s.page.effect.Still? && Visible(s.page, s.target) &&
    Allowed(s.page.revision, s.target, offer)
  then s.(draft := Preview(offer)) else s
}

function Decide(s: Review, approve: bool): Review {
  if approve && s.draft.Preview? && s.page.effect.Still? &&
    Visible(s.page, s.target) && Allowed(s.page.revision, s.target, s.draft.offer)
  then Review(Keep(s.page, s.target, s.draft.offer.action.ArrowRight?), s.target, None)
  else s.(draft := None)
}

lemma NoProposalWrites(s: Review, o: Offer)
  ensures Receive(s, o).page == s.page
  ensures Decide(Receive(s, o), false).page == s.page
  ensures !Allowed(s.page.revision, s.target, o) ==> Receive(s, o) == s
  ensures s.draft.None? && !Allowed(s.page.revision, s.target, o)
          ==> Decide(Receive(s, o), true) == s
{}

lemma StalePreviewCannotCommit(s: Review)
  requires s.draft.Preview?
  requires s.draft.offer.revision != s.page.revision || s.draft.offer.stroke != s.target
  ensures Decide(s, true).page == s.page
{}

lemma OneKeptMotion(s: Review, o: Offer)
  requires Visible(s.page, s.target) && s.page.effect.Still?
  requires Allowed(s.page.revision, s.target, o)
  ensures Receive(s, o).draft == Preview(o)
  ensures var kept := Decide(Receive(s, o), true);
          kept.page.effect == Motion(s.target, o.action.ArrowRight?, s.page.revision+1) &&
          kept.page.ink == s.page.ink && kept.page.revision == s.page.revision + 1 &&
          Decide(Receive(kept, o), true) == kept &&
          Undo(kept.page, kept.page.revision) == s.page.(revision := s.page.revision+2)
{
  UndoRestoresInk(s.page, s.target, o.action.ArrowRight?);
}
