-module(answer_laws).
-export([view/4, revoked/3, private/2, pending/1, available/0]).

% Observe an answer only after the host accepted a read-bound response.
% Current means the same live tab, share and revision. Polling only tells the
% client that a reply exists. The ordinary receipt path cannot play it.
-law #{name => {answer_revoked, [phase, ready, request]}, ensures => revoked}.
-proof ~"""
simp [«revoked/3», «view/4», Erlang.erlang.«=:=/2»]
""".

-law #{name => {answer_private, [phase, ready]}, ensures => private}.
-proof ~"""
simp [«private/2», «view/4», Erlang.erlang.«=:=/2»]
split <;> simp_all [Erlang.erlang.«element/2»]
""".

-law #{name => {answer_pending, [request]}, ensures => pending}.
-proof ~"""
simp [«pending/1», «view/4», Erlang.erlang.«=:=/2»]
""".

-law #{name => {answer_available, []}, ensures => available}.
-proof ~"""
simp [«available/0», «view/4», Erlang.erlang.«=:=/2»]
""".

view(true, queued, true, listen) -> {true, true};
view(true, queued, true, _) -> {true, false};
view(_, _, _, _) -> {false, false}.

revoked(Phase, Ready, Request) ->
    view(false, Phase, Ready, Request) =:= {false, false}.
private(Phase, Ready) ->
    erlang:element(2, view(true, Phase, Ready, poll)) =:= false.
pending(Request) ->
    view(true, offered, true, Request) =:= {false, false} andalso
    view(true, sending, true, Request) =:= {false, false} andalso
    view(true, uncertain, true, Request) =:= {false, false} andalso
    view(true, unavailable, true, Request) =:= {false, false} andalso
    view(true, queued, false, Request) =:= {false, false}.
available() ->
    view(true, queued, true, poll) =:= {true, false} andalso
    view(true, queued, true, listen) =:= {true, true}.
