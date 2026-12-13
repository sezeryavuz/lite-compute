#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
reference=rocker/r-ver:4.6.2@sha256:b344cf44c8cfb787d9e091cb88a9694fbc771e7600edaa7b545030babfc05bf3
docker run --rm --pull=never --name lite-compute-dev-ref --network none \
    --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m,mode=1777 \
    --cap-drop ALL --security-opt no-new-privileges --user 65532:65532 \
    --memory 512m --cpus 1 --pids-limit 60 -e OPENBLAS_NUM_THREADS=1 -e HOME=/tmp \
    -i "$reference" Rscript --vanilla - < tests/science/oracle.R
