#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
python3 -m venv build/checks
build/checks/bin/python -m pip --isolated --disable-pip-version-check install \
    --no-cache-dir --only-binary :all: --require-hashes -r tests/maintenance/requirements.txt
build/checks/bin/python -B tests/maintenance/apispec.py --acquire
