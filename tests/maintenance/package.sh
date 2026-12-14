#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
. tests/maintenance/env.sh
case "$target" in linux-*|darwin-*) ;; *) exit 1 ;; esac
root="$PWD/dist/$(git rev-parse HEAD)/$target"
tmp=$(mktemp -d "$PWD/build/lite-compute-dev-unpack.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
(cd "$root" && shasum -a 256 -c SHA256SUMS)
tar -xzf "$root/litecompute-$target.tar.gz" -C "$tmp"
test "$(go tool buildid "$tmp/litecompute/litecompute")" = "$target-$(git rev-parse HEAD)"
cmp "$exe" "$tmp/litecompute/litecompute"
python3 -IB tests/maintenance/package_inputs.py "build/$target"
"$tmp/litecompute/litecompute" probe
python3 -IB tests/maintenance/installed.py "$tmp/litecompute/litecompute"
case "$target" in
    darwin-arm64) inventory=packaging/sqlite-darwin-arm64.txt ;;
    linux-amd64|linux-arm64) inventory=packaging/sqlite-linux.txt ;;
    *) exit 1 ;;
esac
"$tmp/litecompute/litecompute" sqlite-info > "$tmp/inventory"
cmp "$inventory" "$tmp/inventory"
python3 tests/contract/motion.py "$tmp/litecompute/litecompute"
test -z "$(git status --porcelain)"
