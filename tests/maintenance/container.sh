#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
revision=$(git rev-parse HEAD)
image="lite-compute-dev:$revision"
docker build --build-arg REVISION="$revision" -t "$image" .
test "$(docker image inspect "$image" --format '{{.Config.User}}')" = "65532:65532"
python3 -IB tests/maintenance/image_probe.py "$image"
LC_HOSTED_FULL=1 python3 -B tests/performance/hosted.py "$image"
python3 -B tests/performance/client_host.py "$image"
python3 -B tests/maintenance/managed_container.py "$image"
