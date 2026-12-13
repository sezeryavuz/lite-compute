GO ?= go
PYTHON ?= python3
TARGET := $(shell $(GO) env GOOS)-$(shell $(GO) env GOARCH)
OUT := build/$(TARGET)
REV := $(shell git rev-parse --verify HEAD 2>/dev/null || echo development)

.PHONY: build check test ci runtime
build:
	$(GO) build -trimpath -buildvcs=false -ldflags "-s -w -X main.revision=$(REV)" -o $(OUT)/litecompute ./cmd/litecompute

runtime:
	test -f $(OUT)/runtime.lock.json || $(PYTHON) packaging/runtime.py $(TARGET)
	mkdir -p $(OUT)/workers
	cp workers/*.py $(OUT)/workers/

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
