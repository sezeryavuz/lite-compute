#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
out=$1
mkdir -p "$out/Go"
cp "$(go env GOROOT)/LICENSE" "$out/Go/"
go list -deps -f '{{with .Module}}{{if not .Main}}{{.Path}} {{.Version}} {{.Dir}}{{end}}{{end}}' ./cmd/litecompute |
  LC_ALL=C sort -u | while read -r name version dir; do
    test -n "$dir" || continue
    dest="$out/$name@$version"
    mkdir -p "$dest"
    test -f "$dir/LICENSE"
    for path in "$dir"/LICENSE* "$dir"/NOTICE*; do
      if test -f "$path"; then install -m 0644 "$path" "$dest/"; fi
    done
  done
test -f "$out"/modernc.org/sqlite@*/LICENSE
