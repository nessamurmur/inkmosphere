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
erlc +debug_info -o "$work" proofs/revision_law.erl
elixir -pa "$work" -pa "$PWD/sheet/build/erlang-shipment/paper_sheet/ebin" -e '
  {:ok, _} = Lynx.Bytecode.start_link([])
  reports = Lynx.Laws.verify([:revision_law], cache: false)
  IO.inspect(reports)
  unless Enum.all?(reports, &(&1.status == :ok and &1.diagnostics == [])) and
         Enum.any?(reports, &(&1.module == "Erlang.paper")) and
         Enum.any?(reports, fn report ->
           Enum.any?(report.theorems, &(&1.name == "reject_stale/2"))
         end), do: System.halt(1)
'
