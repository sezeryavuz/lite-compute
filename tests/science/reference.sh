#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
[ "$#" -le 1 ] || exit 2
case ${1-core} in
    core) input=tests/science/oracle.R ;;
    range) input=tests/science/range_adaptive.R ;;
    factorial) input=tests/science/factorial_tails.R ;;
    fit-scales) input=tests/science/fit_scales.R ;;
    limits) input=tests/science/limits.R ;;
    shapes) input=tests/science/small_shapes.R ;;
    range-builtins) input=tests/science/range_builtin.R ;;
    *) exit 2 ;;
esac
reference=rocker/r-ver:4.6.2@sha256:b344cf44c8cfb787d9e091cb88a9694fbc771e7600edaa7b545030babfc05bf3
exec docker run --rm --pull=never --name lite-compute-dev-ref --network none \
    --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m,mode=1777 \
    --cap-drop ALL --security-opt no-new-privileges --user 65532:65532 \
    --memory 512m --cpus 1 --pids-limit 60 -e OPENBLAS_NUM_THREADS=1 -e HOME=/tmp \
    -i "$reference" Rscript --vanilla - < "$input"
