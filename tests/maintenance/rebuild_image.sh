#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Run after the default container rehearsal and a clean native install.
set -eu
. tests/maintenance/env.sh
case "$target" in linux-amd64|linux-arm64) ;; *) exit 1 ;; esac
test -z "$(git status --porcelain)"
revision=$(git rev-parse HEAD)
first="lite-compute-dev:$revision"
second="lite-compute-dev:offline-$revision"
test "$(docker image inspect "$first" --format '{{.Config.User}}')" = "65532:65532"
python3 -B packaging/offline.py "$target"
python3 -B packaging/offline.py "$target" --check
docker buildx build --no-cache --network none --load --provenance=false \
    --platform "linux/$(go env GOARCH)" --build-arg OFFLINE=1 \
    --build-arg REVISION="$revision" -t "$second" .
test "$(docker image inspect "$second" --format '{{.Config.User}}')" = "65532:65532"
python3 -IB tests/maintenance/image_tree.py "$first" "$second"
python3 -IB tests/maintenance/image_probe.py "$second"
test -z "$(git status --porcelain)"
