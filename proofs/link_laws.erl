-module(link_laws).
-export([step/2, unchanged/1, retry/0, reversible/0, upgrade/0]).

% The states describe ownership of the one project plugin file, never access
% to an account. A byte mismatch has the same status as a foreign plugin.
-law #{name => {foreign_link, [action]}, ensures => unchanged}.
-proof ~"""
simp [«unchanged/1», «step/2», Erlang.erlang.«=:=/2»]
""".

-law #{name => {link_retry, []}, ensures => retry}.
-proof ~"""
simp [«retry/0», «step/2», Erlang.erlang.«=:=/2»]
""".

-law #{name => {link_roundtrip, []}, ensures => reversible}.
-proof ~"""
simp [«reversible/0», «step/2», Erlang.erlang.«=:=/2»]
""".

-law #{name => {link_upgrade, []}, ensures => upgrade}.
-proof ~"""
simp [«upgrade/0», «step/2», Erlang.erlang.«=:=/2»]
""".

% earlier is an exact template pointing at a validated older installation.
% Missing or changed installations are foreign. Only install can switch.
step(foreign, _) -> {foreign, false};
step(earlier, unlink) -> {earlier, false};
step(_, install) -> {owned, true};
step(_, unlink) -> {absent, true};
step(State, _) -> {State, false}.

unchanged(Action) ->
    step(foreign, Action) =:= {foreign, false}.
retry() ->
    step(owned, install) =:= {owned, true} andalso
    step(absent, unlink) =:= {absent, true}.
reversible() ->
    step(absent, install) =:= {owned, true} andalso
    step(owned, unlink) =:= {absent, true}.

upgrade() ->
    step(earlier, unlink) =:= {earlier, false} andalso
    step(earlier, install) =:= step(owned, install) andalso
    step(earlier, install) =:= {owned, true} andalso
    step(foreign, install) =:= {foreign, false}.
