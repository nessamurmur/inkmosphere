-module(dispatch_laws).
-export([step/3, revoked/2, once/0, settled/1]).

% Reference for one private offer after host-side revision, expiry, ownership
% and identity checks. The boolean result denotes a single disclosure of the
% PNG and words to a writable plugin pipe, never eventual model delivery.
-law #{name => {inactive_offer, [phase, receipt]}, ensures => revoked}.
-proof ~"""
simp [«revoked/2», «step/3», Erlang.erlang.«=:=/2»]
""".

-law #{name => {claim_once, []}, ensures => once}.
-proof ~"""
simp [«once/0», «step/3», Erlang.erlang.«=:=/2»]
""".

-law #{name => {terminal_receipt, [receipt]}, ensures => settled}.
-proof ~"""
simp [«settled/1», «step/3», Erlang.erlang.«=:=/2»]
""".

step(Phase, _, false) -> {Phase, false};
step(offered, claim, true) -> {sending, true};
step(offered, unavailable, true) -> {unavailable, false};
step(sending, queued, true) -> {queued, false};
step(sending, uncertain, true) -> {uncertain, false};
step(sending, unavailable, true) -> {unavailable, false};
step(Phase, _, _) -> {Phase, false}.

revoked(Phase, Receipt) ->
    step(Phase, Receipt, false) =:= {Phase, false}.
once() ->
    step(offered, claim, true) =:= {sending, true} andalso
    step(sending, claim, true) =:= {sending, false}.
settled(Receipt) ->
    step(queued, Receipt, true) =:= {queued, false} andalso
    step(uncertain, Receipt, true) =:= {uncertain, false} andalso
    step(unavailable, Receipt, true) =:= {unavailable, false}.
