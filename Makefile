# SPDX-License-Identifier: Apache-2.0
GO ?= go
PYTHON ?= python3
TARGET := $(shell $(GO) env GOOS)-$(shell $(GO) env GOARCH)
OUT := build/$(TARGET)
REV := $(shell git rev-parse --verify HEAD 2>/dev/null || echo development)

.PHONY: build check test ci runtime notices bundle
build:
	CGO_ENABLED=$(if $(filter darwin-arm64,$(TARGET)),1,0) GOAMD64=v1 GOARM64=v8.0 \
	    $(GO) build -mod=readonly -trimpath -buildvcs=false \
	    -ldflags "-s -w -buildid=$(TARGET)-$(REV) -X main.revision=$(REV)" \
	    -o $(OUT)/litecompute ./cmd/litecompute

runtime:
	test -f $(OUT)/runtime.lock.json || $(PYTHON) packaging/runtime.py $(TARGET)
	cmp packaging/runtime.lock.json $(OUT)/runtime.lock.json
	mkdir -p $(OUT)/workers
	cp workers/*.py $(OUT)/workers/

notices:
	sh packaging/go-notices.sh $(OUT)/licenses
	$(PYTHON) -B packaging/notices.py $(OUT)
	$(PYTHON) -B packaging/attribution.py $(OUT) go $(TARGET)
	$(PYTHON) -B packaging/attribution.py $(OUT) $(TARGET)

bundle: build runtime notices
	$(PYTHON) -B packaging/bundle.py $(TARGET) $(REV)

check:
	test -z "$$(gofmt -l cmd internal migrations web packaging workers)"
	$(GO) mod verify
	$(GO) vet ./...
	$(GO) test -race ./...
	$(PYTHON) tests/science/independent.py

test: build runtime
	$(GO) test ./...
	$(PYTHON) tests/contract/motion.py $(OUT)/litecompute

ci: check test
