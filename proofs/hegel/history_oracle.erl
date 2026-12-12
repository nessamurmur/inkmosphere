% Stateless test adapter. Each line is a trace. All validation, decisions and
% visibility updates run in the exported production Gleam modules.
-module(history_oracle).
-export([main/0]).

main() ->
    case io:get_line("") of
        eof -> ok;
        Line ->
            [Trace] = json:decode(iolist_to_binary(Line)),
            {Observations, _} = lists:mapfoldl(fun step/2, paper:new(), Trace),
            io:put_chars([json:encode(Observations), $\n]),
            main()
    end.

step(Data, State) ->
    case wire:parse(iolist_to_binary(json:encode(Data))) of
        {ok, Event} ->
            case paper:decide(State, Event) of
                {append, Next} -> observe(append, Next);
                {retry, N} -> observe({retry, N}, State);
                {reject, _} -> observe(rejected, State)
            end;
        {error, _} -> observe(rejected, State)
    end.

observe(Result, State = {state, Revision, _, _, Visible, Past, Future}) ->
    Type = case Result of
        {retry, N} -> N;
        _ -> Result
    end,
    {#{revision => Revision, result => Type, visible => lists:sort(gleam@set:to_list(Visible)),
       undo => top(Past), redo => top(Future)}, State}.

top([]) -> null;
top([{event, _, Base, _} | _]) -> Base + 1.
