#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Pass only reviewed archive bytes and independent calculations to the container.
set -eu
reference=rocker/r-ver:4.6.2@sha256:b344cf44c8cfb787d9e091cb88a9694fbc771e7600edaa7b545030babfc05bf3
python3 -B tests/science/prepare_reference.py "${1:-build/secondary}" |
docker run --rm --pull=never --name lite-compute-dev-secondary --network none \
    --read-only --tmpfs /tmp:rw,exec,nosuid,size=320m,mode=1777 \
    --cap-drop ALL --security-opt=no-new-privileges --user 65532:65532 \
    --memory 768m --pids-limit 80 --cpus 1 -i -e OPENBLAS_NUM_THREADS=1 \
    -e HOME=/tmp/home -e R_LIBS_USER=/tmp/packages "$reference" sh -ec '
        cd /tmp
        tar -xf -
        sha256sum -c r-packages.sha256 >&2
        mkdir -p "$HOME/.R" "$R_LIBS_USER"
        printf "%s\n" "CFLAGS=-O0 -g0" "CXXFLAGS=-O0 -g0" "CXX17FLAGS=-O0 -g0" > "$HOME/.R/Makevars"
        while read -r digest file; do
            R CMD INSTALL --no-multiarch --no-docs --no-html --no-help -l "$R_LIBS_USER" "$file" >&2
        done < r-packages.sha256
        Rscript --vanilla secondary.R
    '
