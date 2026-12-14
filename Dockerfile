# SPDX-License-Identifier: Apache-2.0
FROM --platform=$BUILDPLATFORM golang:1.27.5-bookworm@sha256:d4287285014a0f2664e06158c254c19ac707abbdc2120e66cf6a5b6b6d29ed8f AS control
WORKDIR /src
ENV GOTOOLCHAIN=local CGO_ENABLED=0
COPY go.mod go.sum ./
ARG OFFLINE=0
RUN --mount=type=bind,source=offline,target=/inputs \
    set -eu; \
    case "$OFFLINE" in \
        1) sh /inputs/unpack.sh modules; export GOPROXY=file:///tmp/acquired ;; \
        0) ;; \
        *) exit 2 ;; \
    esac; \
    go mod download; go mod verify; rm -rf /tmp/acquired
COPY cmd/ cmd/
COPY internal/ internal/
COPY packaging/ packaging/
COPY migrations/ migrations/
COPY workers/ workers/
COPY web/ web/
ARG TARGETARCH
ARG REVISION=development
RUN --network=none echo "$REVISION" | grep -Eq '^([0-9a-f]{40}|development)$' && \
    GOARCH=$TARGETARCH GOAMD64=v1 GOARM64=v8.0 go build -mod=readonly -trimpath -buildvcs=false \
    -ldflags "-s -w -buildid=linux-$TARGETARCH-$REVISION -X main.revision=$REVISION" -o /app/litecompute ./cmd/litecompute && \
    GOARCH=$TARGETARCH sh packaging/go-notices.sh /app/licenses

FROM --platform=$BUILDPLATFORM python:3.13.18-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3 AS numerical
WORKDIR /input
COPY packaging/ packaging/
COPY LICENSE NOTICE THIRD_PARTY.md ./
ARG TARGETARCH
ARG OFFLINE=0
RUN --mount=type=bind,source=offline,target=/inputs \
    set -eu; \
    case "$OFFLINE" in \
        1) sh /inputs/unpack.sh "linux-$TARGETARCH"; export LC_OFFLINE=1 LC_DOWNLOADS=/tmp/acquired ;; \
        0) ;; \
        *) exit 2 ;; \
    esac; \
    python3 -B packaging/runtime.py linux-$TARGETARCH; \
    mv build/linux-$TARGETARCH /app; python3 -B packaging/notices.py /app; rm -rf /tmp/acquired
RUN --network=none python3 -B packaging/attribution.py /app linux-$TARGETARCH
COPY workers/*.py /app/workers/

FROM debian:bookworm-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e AS target-libs

FROM --platform=$BUILDPLATFORM python:3.13.18-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3 AS system
ARG TARGETARCH
COPY --from=target-libs /usr/lib/ /base/lib/
COPY --from=target-libs /usr/share/doc/ /base/doc/
COPY --from=target-libs /usr/share/common-licenses/ /base/common/
COPY --from=target-libs /var/lib/dpkg/status /base/db/status
COPY --from=control /app/licenses /review/licenses/
COPY packaging/attribution.py packaging/licenses.json /review/
RUN --network=none python3 -B /review/attribution.py /review go linux-$TARGETARCH
COPY packaging/system.sh /system.sh
RUN --network=none sh /system.sh "$TARGETARCH"

FROM scratch
COPY --from=system /runtime/ /
COPY --from=control /app/ /app/
COPY --from=control /usr/share/doc/ca-certificates/copyright /app/licenses/system/ca-certificates
COPY --from=control /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
COPY --from=numerical /app/ /app/
USER 65532:65532
WORKDIR /app
ENTRYPOINT ["/app/litecompute"]
CMD ["serve", "--hosted"]
