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

## A reproducible bundle can still include the wrong files

Two independent acquisitions of
`4cfe54a2c8766c8562c6864b3a8aac342222cb75` from local and public Git on
the same M1 Pro produced identical output. Installation took 174,966,390
bytes. Both clean checkouts passed the local suites. The public checkout
also ran the disposable client against the installed service.

| File | SHA-256 |
| --- | --- |
| `litecompute` | `6adda9c5f86874ba1b39edf5aca88e9e033e71c58076f05c699622cf9afb29a1` |
| `litecompute-darwin-arm64.tar.gz` (57,539,754 bytes) | `4b8e99053679742a62b3ebbb63b145d08d555ec56c5c89920e52692188b9ab4a` |
| `sbom.spdx.json` | `0713c6e966ff94846ddc6c3a546571c99fbce99d02cfd33108a5a28d6af6273a` |
| `provenance.json` | `f424919ca8273dc5897cd234821e7238903dab6386c80c23427e509c48d51070` |

In a separate disposable copy of that revision the packager also included
an unlisted worker, an extra notice and changed bytes in the dependency
lock, the interpreter notice and the project notice. The two additions
contained inert synthetic text. The other three edits each appended a
newline. Inspecting the private test archive confirmed all five changes.
None of these test archives was published.

Starting with `975d7ce` the packager checks the exact worker and license
trees, the reviewed interpreter tree and the project files before and
after assembly. The output directory appears only after assembly. A
repeated build must match the existing directory. Keep the host and build
inputs private and stable during the build. These checks cannot establish
the trustworthiness of an operator who can also modify the compiler or
the expected inventory.

## Installed files

With the `37388cc` launcher on macOS, five out of 15 alterations escaped
detection. These were additional hard links to a worker, the lock and a
standard library file, a symbolic link in place of the lock and an
additional empty Python directory. The negative tests use a disposable
copy. The checks at `75c6f78` refuse these cases and a named pipe in place
of the lock. Interpreter links pinned by the runtime manifest are still
permitted. These startup checks supplement verification of the signed
distribution by an operator once signatures are available. Always use
a trusted local installation and prevent concurrent changes to the runtime.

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
