#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
. tests/maintenance/env.sh
case "$target" in linux-*|darwin-*) ;; *) exit 1 ;; esac
root="$PWD/dist/$(git rev-parse HEAD)/$target"
tmp=$(mktemp -d "$PWD/build/lite-compute-dev-unpack.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
# Local consistency check only. Release verification needs an independent digest.
index=$(shasum -a 256 "$root/SHA256SUMS" | cut -c1-64)
python3 -ISB packaging/verify_candidate.py "$root" --target "$target" \
    --revision "$(git rev-parse HEAD)" --index-sha256 "$index"
python3 -ISB tests/maintenance/candidate.py "$root"
tar -xzf "$root/litecompute-$target.tar.gz" -C "$tmp"
test "$(go tool buildid "$tmp/litecompute/litecompute")" = "$target-$(git rev-parse HEAD)"
cmp "$exe" "$tmp/litecompute/litecompute"
python3 -IB tests/maintenance/package_inputs.py "build/$target"
"$tmp/litecompute/litecompute" probe --numerics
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
