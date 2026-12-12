-module(test_path).
-export([new/0]).
new() ->
    Path = filename:join(os:getenv("TMPDIR", "/tmp"),
                         "paper-" ++ binary_to_list(binary:encode_hex(crypto:strong_rand_bytes(16)))),
    unicode:characters_to_binary(Path).
