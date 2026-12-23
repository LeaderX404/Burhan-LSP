#!/bin/sh
set -eu
root=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
if [ "$#" -ne 1 ]; then
    printf '%s\n' 'usage: sh verify.sh /absolute/path/to/burhan/لينكس/إكس86_64/بذرة1' >&2
    exit 2
fi
seed=$(realpath -- "$1")
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
"$seed" "$root/src/server.برهان" -o "$temp/burhan-lsp-core"
timeout 25 python3 "$root/tests/integration.py" "$temp/burhan-lsp-core" "$seed"
