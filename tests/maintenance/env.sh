#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
version=$(python3 -c 'import json;print(json.load(open("packaging/toolchain.json"))["version"])')
export PATH="$PWD/build/_tools/$version/go/bin:$PWD/build/checks/bin:$PATH"
export GOWORK=off GOTOOLCHAIN=local GOENV=off GOFLAGS=-mod=readonly
export GOCACHE="$PWD/build/cache/go" GOPATH="$PWD/build/_modules" GOPROXY=off
export PYTHONDONTWRITEBYTECODE=1 LC_OFFLINE=1 RUFF_NO_CACHE=true
test "$(go env GOVERSION)" = "$version"
target="$(go env GOOS)-$(go env GOARCH)"
exe="build/$target/litecompute"
test -x "$exe"
