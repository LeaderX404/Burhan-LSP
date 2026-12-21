#!/bin/sh
set -eu
root=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
if [ "$#" -ne 1 ]; then
    printf '%s\n' 'usage: sh verify-native.sh /path/to/stdio-enabled/seed' >&2
    exit 2
fi
seed=$(realpath -- "$1")
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
"$seed" "$root/burhan-lsp.burhan" -o "$temp/burhan-lsp"
timeout 25 python3 "$root/tests/native_stdio.py" "$temp/burhan-lsp"
