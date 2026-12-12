% Stateless test adapter. Each line is a trace. All validation, decisions and
% visibility updates run in the exported production Gleam modules.
-module(history_oracle).
-export([main/0]).

main() ->
    case io:get_line("") of
        eof -> ok;
        Line ->
            Query = json:decode(iolist_to_binary(Line)),
            io:put_chars([json:encode(run(Query)), $\n]),
            main()
    end.

run([Trace]) ->
    {Observations, _} = lists:mapfoldl(fun step/2, paper:new(), Trace),
    Observations;
run([<<"recover">>, Trace, Fraction]) ->
    Path = filename:join(os:getenv("INK_EBIN"), "recovery.paper"),
    {ok, File} = file:open(Path, [exclusive, write, binary]),
    ok = file:close(File),
    try recover(list_to_binary(Path), Trace, Fraction)
    after file:delete(Path) end.

% The native launcher can open arbitrary paths. Simulate a torn append
% after the format header, retaining its refusal to modify unknown files.
recover(Path, Trace, Fraction) ->
    Events = lists:map(fun(Data) ->
        {ok, E} = wire:parse(iolist_to_binary(json:encode(Data))),
        {ok, nil} = journal:append(Path, gleam@json:to_string(wire:encode(E))),
        E
    end, Trace),
    {ok, Whole} = file:read_file(Path),
    Header = byte_size(<<"Digital Paper 1\t">>),
    Cut = Header + (byte_size(Whole) - Header) * Fraction div 1000,
    Prefix = binary:part(Whole, 0, Cut),
    ok = file:write_file(Path, Prefix),
    Count = length(binary:matches(Prefix, <<"\n">>)),
    Name = hegel_recovery_sheet,
    {ok, {started, Pid, _}} = paper_sheet:start(Path, Name),
    unlink(Pid),
    Sheet = gleam@erlang@process:named_subject(Name),
    try
        Initial = lists:sublist(Events, Count),
        {events, Initial} = paper_sheet:call(Sheet, snapshot),
        lists:foreach(fun({event, _, Base, _} = E) ->
            Rev = Base + 1,
            {accepted, Rev} = paper_sheet:call(Sheet, {commit, E})
        end, Events ++ lists:reverse(Events)),
        {events, Events} = paper_sheet:call(Sheet, snapshot),
        {ok, Whole} = file:read_file(Path),
        Count
    after gen_server:stop(Pid) end.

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
