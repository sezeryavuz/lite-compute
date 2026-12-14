#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Reuse verified download and Go module inputs, never the executable, compiler
# cache, installed runtime or generated metadata from the first checkout.
set -eu
. tests/maintenance/env.sh
revision=$(git rev-parse HEAD)
first=$PWD
test -z "$(git status --porcelain)"
tmp=$(mktemp -d "$PWD/build/lite-compute-dev-rebuild.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
mkdir "$tmp/home" "$tmp/tmp"
export HOME="$tmp/home" TMPDIR="$tmp/tmp" GIT_TERMINAL_PROMPT=0 GIT_CONFIG_NOSYSTEM=1
downloads=$(cd "${LC_DOWNLOADS:-build/downloads}" && pwd -P)
modules=$(go env GOMODCACHE)
export LC_DOWNLOADS="$downloads" GOMODCACHE="$modules"
git clone -q --no-local --no-tags --depth=1 --no-recurse-submodules "$first" "$tmp/source"
(
    cd "$tmp/source"
    test "$(git rev-parse HEAD)" = "$revision"
    test ! -e build
    python3 -B packaging/install.py
    . tests/maintenance/env.sh
    make REV=development build
    if python3 -B packaging/bundle.py "$target" "$revision" > "$tmp/refusal" 2>&1; then
        echo 'Bundled the wrong build' >&2
        exit 1
    fi
    grep -qx 'Unexpected binary identity, target or build settings' "$tmp/refusal"
    test ! -e "dist/$revision/$target/provenance.json"
    make bundle
    test -z "$(git status --porcelain)"
)
compare_candidate() {
    cmp "$first/$1" "$tmp/source/$1"
}
compare_candidate "$exe"
for part in "litecompute-$target.tar.gz" sbom.spdx.json provenance.json SHA256SUMS
do
    compare_candidate "dist/$revision/$target/$part"
done
printf 'Rebuilt %s on %s. Binary, archive, SBOM, provenance and checksums are identical.\n' "$revision" "$target"
