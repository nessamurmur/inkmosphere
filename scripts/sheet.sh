#!/bin/sh
# Keep the packaged sheet on the same OTP release used to build it.
set -eu
ROOTDIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
BINDIR="$ROOTDIR/erts/bin"
export ROOTDIR BINDIR
export EMU=beam PROGNAME=erl
exec "$BINDIR/erlexec" -noshell -pa "$ROOTDIR"/sheet/*/ebin \
  -eval 'paper_sheet@@main:run(paper_sheet)' -extra
