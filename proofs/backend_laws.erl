-module(backend_laws).
-export([valid/1, base_ok/9, conflict/11, retry/9, changed/11, at_limit/0, advances/1]).

% Exercise paper:decide with arbitrary history and an existing key. Other
% entries are unconstrained. Returning a Retry cannot return a new state.
-law #{name => {retry_same, [id, base, change, revision, ids, log, visible, past, future]},
       requires => base_ok, ensures => retry}.
-proof ~"""
cases ids <;> simp [«base_ok/9», Erlang.erlang.«is_map/1»] at requires
cases base <;> simp [«valid/1», Erlang.erlang.«is_integer/1»] at requires
simp [«retry/9», Erlang.maps.«put/3», Erlang.paper.«decide/2», Erlang.erlang.«element/2»,
  Erlang.gleam_stdlib.«map_get/2», Erlang.maps.«find/2», Lynx.Term.mapLookup,
  Erlang.erlang.«=:=/2»]
""".

-law #{name => {id_conflict, [id, base, old, other, proposed, revision, ids, log, visible, past, future]},
       requires => conflict, ensures => changed}.
-proof ~"""
cases ids <;> simp [«conflict/11», Erlang.erlang.«is_map/1», Erlang.erlang.«=/=/2»] at requires
simp [«changed/11», Erlang.maps.«put/3», Erlang.paper.«decide/2», Erlang.erlang.«element/2»,
  Erlang.gleam_stdlib.«map_get/2», Erlang.maps.«find/2», Lynx.Term.mapLookup,
  Erlang.erlang.«=:=/2», requires]
""".

-law #{name => {overflow, []}, ensures => at_limit}.
-proof ~"""
simp [«at_limit/0», Erlang.paper.«next_revision/2», Erlang.erlang.«=:=/2»]
""".

-law #{name => {increments, [base]}, requires => valid, ensures => advances}.
-proof ~"""
cases base <;> simp [«valid/1», Erlang.erlang.«is_integer/1», Erlang.erlang.«>=/2», Erlang.erlang.«</2»] at requires
simp [«advances/1», Erlang.paper.«next_revision/2», Erlang.erlang.«</2», Erlang.erlang.«=:=/2», requires.2]
""".

base_ok(_,Base,_,_,Ids,_,_,_,_) -> is_map(Ids) andalso valid(Base).
conflict(Id,Base,Old,Other,Proposed,_,Ids,_,_,_,_) ->
  is_map(Ids) andalso {event,Id,Base,Old} =/= {event,Id,Other,Proposed}.
valid(Base) -> is_integer(Base) andalso Base >= 0 andalso Base < 4_294_967_295.
retry(Id, Base, Change, Revision, Ids, Log, Visible, Past, Future) ->
  E = {event, Id, Base, Change},
  S = {state, Revision, Log, maps:put(Id, E, Ids), Visible, Past, Future},
  paper:decide(S, E) =:= {retry, Base + 1}.
changed(Id, Base, Old, Other, Proposed, Revision, Ids, Log, Visible, Past, Future) ->
  E = {event, Id, Base, Old},
  S = {state, Revision, Log, maps:put(Id, E, Ids), Visible, Past, Future},
  paper:decide(S, {event, Id, Other, Proposed}) =:= {reject, <<"id_conflict">>}.
at_limit() -> paper:next_revision(4_294_967_295, 4_294_967_295) =:= {error, nil}.
advances(Base) -> paper:next_revision(Base, Base) =:= {ok, Base + 1}.
