-module(fresh_laws).
-export([is_stale/9, reject/9, unseen/7, exhausted/7]).

-law #{name => {fresh_stale, [current, base, id, change, ids, log, visible, past, future]},
       requires => is_stale, ensures => reject}.
-proof ~"""
cases ids <;> simp [«is_stale/9», «unseen/7», Erlang.erlang.«is_map/1»,
  Erlang.maps.«find/2», Erlang.erlang.«=:=/2», Erlang.erlang.«=/=/2»] at requires
rename_i entries
cases h : Lynx.Term.mapLookup entries id <;> simp [h] at requires
simp [«reject/9», Erlang.paper.«decide/2», Erlang.erlang.«element/2»,
  Erlang.gleam_stdlib.«map_get/2», Erlang.maps.«find/2», Erlang.erlang.«=:=/2»,
  Erlang.paper.«fresh/2», Erlang.paper.«next_revision/2», h, requires]
""".

-law #{name => {fresh_exhausted, [id, change, ids, log, visible, past, future]},
       requires => unseen, ensures => exhausted}.
-proof ~"""
cases ids <;> simp [«unseen/7», Erlang.erlang.«is_map/1»,
  Erlang.maps.«find/2», Erlang.erlang.«=:=/2»] at requires
rename_i entries
cases h : Lynx.Term.mapLookup entries id <;> simp [h] at requires
simp [«exhausted/7», «reject/9», Erlang.paper.«decide/2», Erlang.erlang.«element/2»,
  Erlang.gleam_stdlib.«map_get/2», Erlang.maps.«find/2», Erlang.erlang.«=:=/2»,
  Erlang.paper.«fresh/2», Erlang.paper.«next_revision/2», h]
""".

unseen(Id, _, Ids, _, _, _, _) -> is_map(Ids) andalso maps:find(Id, Ids) =:= error.
is_stale(Current, Base, Id, Change, Ids, Log, Visible, Past, Future) ->
  Base =/= Current andalso unseen(Id, Change, Ids, Log, Visible, Past, Future).
reject(Current, Base, Id, Change, Ids, Log, Visible, Past, Future) ->
  S = {state, Current, Log, Ids, Visible, Past, Future},
  paper:decide(S, {event, Id, Base, Change}) =:= {reject, <<"stale">>}.
exhausted(Id, Change, Ids, Log, Visible, Past, Future) ->
  reject(4_294_967_295, 4_294_967_295, Id, Change, Ids, Log, Visible, Past, Future).
