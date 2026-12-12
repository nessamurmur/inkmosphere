-module(revision_law).
-export([different/2, stale_rejected/2]).

-law #{name => {reject_stale, [current, base]},
       requires => different, ensures => stale_rejected}.
-proof ~"""
simp [«different/2», Erlang.erlang.«=/=/2»] at requires
simp [«stale_rejected/2», Erlang.paper.«next_revision/2», Erlang.erlang.«=:=/2», requires]
""".

different(Current, Base) -> Base =/= Current.
stale_rejected(Current, Base) -> paper:next_revision(Current, Base) =:= {error, nil}.
