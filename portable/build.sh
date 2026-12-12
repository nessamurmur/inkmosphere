#!/usr/bin/env bash
# Keep existing command lines working. Desktop setup uses this same builder.
set -euo pipefail
exec python3 -IB "$(dirname "$0")/build.py" "$@"
