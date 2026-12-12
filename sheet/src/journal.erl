-module(journal).
-define(HEADER, "Digital Paper 1\t").
-export([path/0, read_line/0, load/1, append/2]).

path() ->
    unicode:characters_to_binary(os:getenv("PAPER_LOG_PATH")).

read_line() ->
    case io:get_line("") of
        eof -> {error, nil};
        {error, _} -> {error, nil};
        Line -> {ok, unicode:characters_to_binary(string:trim(Line))}
    end.

%% A newline commits a complete frame. Only an unfinished final frame can be
%% discarded. A checksum mismatch on a complete frame must fail closed.
load(Path) ->
    case file:read_file(Path) of
        {error, enoent} -> {ok, []};
        {error, _} -> {error, <<"Cannot read sheet">>};
        {ok, <<>>} -> {ok, []};
        {ok, <<?HEADER, Bytes/binary>> = File} ->
            try
                [Tail | Frames] = lists:reverse(binary:split(Bytes, <<"\n">>, [global])),
                Lines = lists:reverse([checked(F) || F <- Frames]),
                case byte_size(Tail) of
                    0 -> ok;
                    N -> truncate_tail(Path, byte_size(File) - N)
                end,
                {ok, Lines}
            catch _:_ -> {error, <<"Damaged sheet record">>} end;
        {ok, _} -> {error, <<"Unrecognized sheet format">>}
    end.

checked(Frame) ->
    [Checksum, Json] = binary:split(Frame, <<"\t">>),
    Checksum = integer_to_binary(erlang:crc32(Json)),
    Json.

truncate_tail(Path, Length) ->
    {ok, F} = file:open(Path, [read, write, binary, raw]),
    try
        {ok, Length} = file:position(F, Length),
        ok = file:truncate(F),
        ok = file:sync(F)
    after file:close(F) end.

append(Path, Json) ->
    Row = [integer_to_binary(erlang:crc32(Json)), 9, Json, 10],
    case file:open(Path, [append, binary, raw]) of
        {error, _} -> {error, nil};
        {ok, F} ->
            try
                %% The first row identifies the file before recovery may trim a torn tail.
                {ok, Position} = file:position(F, eof),
                Data = case Position of 0 -> [?HEADER, Row]; _ -> Row end,
                ok = file:write(F, Data),
                ok = file:sync(F),
                {ok, nil}
            catch _:_ -> {error, nil}
            after file:close(F) end
    end.
