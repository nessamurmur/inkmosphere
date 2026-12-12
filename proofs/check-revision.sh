#!/usr/bin/env bash
# Run at the project root with a checkout of Lynx v0.2.0 and Lean 4.36.0.
set -euo pipefail
: "${LYNX_HOME:?Set LYNX_HOME to the Lynx v0.2.0 checkout}"
LYNX_HOME="$(cd "$LYNX_HOME" && pwd)"
test "$(git -C "$LYNX_HOME" rev-parse HEAD)" = 4c49ca1100244200c053c6dc5d18309834302a7e || {
  echo "Expected Lynx v0.2.0" >&2
  exit 1
}
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
(cd sheet && gleam export erlang-shipment)
(
  cd "$LYNX_HOME"
  lake --dir Lean build Lynx Lynx.Runner
  erlc +debug_info -o "$work" src/*.erl
  elixirc -pa "$work" -o "$work" lib/*.ex lib/lynx/*.ex
)
erlc +debug_info -o "$work" proofs/{revision_law,backend_laws,fresh_laws,dispatch_laws,link_laws,answer_laws}.erl
elixir -pa "$work" -pa "$PWD/sheet/build/erlang-shipment/paper_sheet/ebin" \
  -pa "$PWD/sheet/build/erlang-shipment/gleam_stdlib/ebin" -e '
  {:ok, _} = Lynx.Bytecode.start_link([])
  # Checking a known ID or a stale/exhausted base must never reach the
  # projection step. Doing so raises a cutoff and fails the proof.
  reports = Lynx.Laws.verify([:revision_law, :backend_laws, :fresh_laws, :dispatch_laws, :link_laws, :answer_laws],
    cache: false, cutoffs: [{:paper, :apply_fresh, 3}])
  expected = ~w(answer_available/0 answer_pending/1 answer_private/2 answer_revoked/3
                claim_once/0 foreign_link/1 fresh_exhausted/7 fresh_stale/9 id_conflict/11
                inactive_offer/2 increments/1 link_retry/0 link_roundtrip/0 link_upgrade/0 overflow/0 reject_stale/2
                retry_same/9 terminal_receipt/1)
  checked = for report <- reports, theorem <- report.theorems, do: theorem.name
  unless Enum.all?(reports, &(&1.status == :ok and &1.diagnostics == [] and !&1.cached)) and
         Enum.any?(reports, &(&1.module == "Erlang.paper")) and Enum.sort(checked) == expected do
    IO.inspect(reports, limit: :infinity)
    System.halt(1)
  end
  IO.puts("Lynx verified the compiled paper, dispatch, answer and installation references, no cache or diagnostics")
  for name <- expected, do: IO.puts("Verified #{name}")
'
