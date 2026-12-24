#!/usr/bin/env bash
# Build the native Linux app. This also works on desktop installations with
# only the ABI-versioned GTK libraries available to the dynamic linker.
set -euo pipefail
cd "$(dirname "$0")/.."
dest=${1:-target/blood/inkmosphere}
profile=${2:---release}
[[ $profile == --dev || $profile == --release ]] || { echo "Use --release or --dev" >&2; exit 2; }
mkdir -p "$(dirname "$dest")"
if command -v ldconfig >/dev/null; then
    links=$(mktemp -d)
    trap 'rm -rf -- "$links"' EXIT
    ldconfig -p > "$links/libraries"
    for lib in glib-2.0 gio-2.0 gobject-2.0 gtk-3 gdk-3 pango-1.0 pangocairo-1.0 cairo; do
        abi=0
        if [[ $lib == cairo ]]; then abi=2; fi
        path=$(awk -v name="lib$lib.so.$abi" '$1 == name && !found {print $NF; found=1}' "$links/libraries")
        if [[ -f "$path" ]]; then ln -s "$path" "$links/lib$lib.so"; fi
    done
    export LIBRARY_PATH="$links${LIBRARY_PATH:+:$LIBRARY_PATH}"
fi
blood pkg fetch
# Blood 0.0.20 normally selects x86-64-v3. The desktop must also start
# on the x86-64 CPUs supported by the previous Linux release.
BLOOD_CPU="${BLOOD_CPU:-generic}" blood build "$profile" "${3:-app.main}" -o "$dest"
