# Comparing two offline builds

These are unsigned observations from a single macOS arm64 machine. A matching
build ID labels a target and source revision. Only the byte comparison checks
whether two outputs are identical.

## Initial discrepancy

Two clean checkouts of `184f4870a7439b3b50d98198cecf32a179696765` each
produced 174,910,180 installed bytes. The executables differed in 88 bytes.
`go version -m` agreed, while the default linker build IDs had different
action fields. Compiler cache traces showed a difference in the hash of
the compiled cgo runner package. The resulting archives, inventories
and provenance differed. Preserve both sets when investigating a mismatch.

| Compressed bytes | SHA-256 |
| ---: | --- |
| 57,524,791 | `f763320cd4c04afcc486d4a6068de7b73f0c49a8639bb9355653572a3c27b76a` |
| 57,524,792 | `cea28c0534d0c48665ccb480fc3b614a1d4ef67df0d23d0f8948e97132b0687b` |

## Second comparison

For `67db52227ec2aeb961813787e30afbd361759a38` the build pins the linker
ID to the target and revision, the architecture level and cgo choice.
The packager checks the compiler, settings, target and build ID before
writing provenance. A development executable was rejected. Two clean
builds with Go 1.27.5 produced 174,929,695 installed bytes and a
57,526,311-byte archive. All four files below and the checksum list
matched byte for byte.

| File | SHA-256 |
| --- | --- |
| `litecompute` | `3efd2c96337fea5a5b138f1d5f863f5f8ffd74e9ddad7f3f1b8445bc7603c32f` |
| `litecompute-darwin-arm64.tar.gz` | `3aff8fae367ef2f5bd43dadd8c36014aac7990370d130650d9c5ec0f21741050` |
| `sbom.spdx.json` | `96d105a7e1c5a1e3402a1f03876ae9eb38e5a016e0c6cc2794e70dfcfa71bf7a` |
| `provenance.json` | `db6b91d5b7f294dccd3eb1849a1305a3000233edee1fa99f24f5d92743c936d7` |

## Repeat

Follow [maintainer setup](../maintenance/implementation.md). With the
verified downloads present, run the following from the clean source root.

```sh
. tests/maintenance/env.sh
make bundle
sh tests/maintenance/rebuild.sh
```

The script clones the same revision locally into a private temporary
directory, reuses verified download and Go module inputs, then rebuilds
with a fresh home, temporary directory and compiler cache. Keep the first
outputs for comparison. For [release review](../maintenance/release.md)
repeat on independent machines with separately acquired inputs and verify
the source and full dependency inventory. Success on a single machine
does not establish independent provenance or authorization to distribute.
