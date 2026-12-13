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
"$tmp/litecompute/litecompute" probe
python3 tests/contract/motion.py "$tmp/litecompute/litecompute"
test -z "$(git status --porcelain)"
