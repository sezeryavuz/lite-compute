#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
docker run --rm --name lite-compute-dev-ref --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m --memory 512m --cpus 1 -e OPENBLAS_NUM_THREADS=1 -i rocker/r-ver:4.6.2@sha256:b344cf44c8cfb787d9e091cb88a9694fbc771e7600edaa7b545030babfc05bf3 Rscript --vanilla - < tests/science/oracle.R
