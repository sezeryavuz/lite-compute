#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
revision=$(git rev-parse HEAD)
image="lite-compute-dev:$revision"
docker build --build-arg REVISION="$revision" -t "$image" .
test "$(docker image inspect "$image" --format '{{.Config.User}}')" = "65532:65532"
docker run --rm --network none --cpus 1 --memory 1g --pids-limit 72 --cap-drop ALL \
    --security-opt no-new-privileges --read-only --tmpfs /tmp:noexec,nosuid,size=64m,mode=1777 "$image" probe
LC_HOSTED_FULL=1 python3 -B tests/performance/hosted.py "$image"
