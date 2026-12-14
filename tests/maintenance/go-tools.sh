#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
. tests/maintenance/env.sh
export GOBIN="$PWD/build/checks/bin" GOPROXY=https://proxy.golang.org GOSUMDB=sum.golang.org
export GOPRIVATE= GONOPROXY= GONOSUMDB=
cd tests/maintenance/tools
go mod download
go mod verify
GOPROXY=off go install -mod=readonly tool
