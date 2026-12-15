# SPDX-License-Identifier: Apache-2.0
FROM --platform=$BUILDPLATFORM golang:1.27.5-bookworm@sha256:d4287285014a0f2664e06158c254c19ac707abbdc2120e66cf6a5b6b6d29ed8f AS build
ARG TARGETARCH
WORKDIR /src
COPY main_linux.go ./
RUN --network=none GOTOOLCHAIN=local CGO_ENABLED=0 GOARCH=$TARGETARCH go build -trimpath -buildvcs=false -ldflags="-s -w" -o /prepare main_linux.go

FROM scratch
COPY --from=build /prepare /prepare
ENTRYPOINT ["/prepare", "new-empty-volume"]
