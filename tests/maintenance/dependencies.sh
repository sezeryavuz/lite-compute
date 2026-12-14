#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
. tests/maintenance/env.sh
actionlint -shellcheck="" -pyflakes="" .github/workflows/*.yml
govulncheck ./...
python3 tests/maintenance/advisories.py
