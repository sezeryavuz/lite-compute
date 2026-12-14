#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Run in an intermediate stage with a read-only build mount.
set -eu
case "$1" in
    modules|linux-amd64|linux-arm64) ;;
    *) exit 2 ;;
esac
cd /inputs
if ! test -f "$1.tar" || test -L "$1.tar"; then
    echo "Missing or linked offline input for $1" >&2
    exit 1
fi
sha256sum --strict --check "$1.sha256"
mkdir /tmp/acquired
tar -xf "$1.tar" -C /tmp/acquired
