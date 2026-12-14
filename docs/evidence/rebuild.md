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

## After tightening the file checks

For `050a1ebea268d8aa17aac8541291d786016d8eff`, one local clone and one
clean clone from public Git on the same macOS arm64 machine built the
same 175,013,330 installed bytes. Each build was repeated from another
fresh local clone. Both comparisons passed, including the checksum
lists, and the first two outputs also matched each other. The checks
rejected all 22 invalid packaging inputs and all 15 changes to the
installed runtime. The package remains unsigned.

| File | SHA-256 |
| --- | --- |
| `litecompute` | `9ff2ee36acf05161c80c20333d2cdf24d61c5148964ae596065df81c2cb67ac2` |
| `litecompute-darwin-arm64.tar.gz` (57,552,419 bytes) | `9e98014d7822dfecf1939345d22d354b76151468f20dc0043c306ca00921380c` |
| `sbom.spdx.json` | `e7dfbcf0f2eae2cff686c817b9e620309772c1b103946ec4f731a302384802c9` |
| `provenance.json` | `3182d39166990036b7130b16d9ff4a84b596072898affc29d486be77c7009f94` |

## The browser comparison build

At `8463f08bfdd2a05c97f818a004cbf775417d58d4` the local and public
clones each produced a 175,013,330-byte installation on the M1 Pro.
Each passed a fresh local rebuild. Both output directories including
checksums matched. The public clone also completed startup, a restart,
two fresh offline replays and an independent client receipt check.

| File | SHA-256 |
| --- | --- |
| `litecompute` | `9d123e530a1447d167a6b93393a4da5e2f20e26fa8010308e12e02e2a425f52b` |
| `litecompute-darwin-arm64.tar.gz` (57,554,136 bytes) | `d84386617c006002e66664817cafc66388363a105eeab26fd1c8d71490a42e1c` |
| `sbom.spdx.json` | `92431c93b7d21ff735f389d14265cf3e39ef481af13afed2622ce08b92c0e2ed` |
| `provenance.json` | `1021ffaa9e16de03e5c291f111c0e6cca2b88e6b18706c5448f78fcf5c9feddb` |

## Setup on Apple silicon

A [timed acquisition and offline build](setup-7332c04.jsonl) used a
new local clone of `7332c047b2feadcda768db5adfaa74954e5002ae` in a
directory with spaces. It ran on the 16 GiB M1 Pro alongside other
checks, with a new home directory and two Go scheduler threads.
The first six verified archives totaled 135,441,540 bytes. Their
network and file transfer time was 3.634 seconds. This includes
the compiler archive, numerical inputs and notices. The separate Go
module command took 3.573 s. Its wire bytes were not measured. Initial
compiler extraction and verification took 9.650 s. The full install
through the worker probe took **41.641 s**.

The second command on the same tree used offline mode, preserved the
cache and checked the extracted compiler again in 5.137 s. Go module
resolution took 0.016 s. It reported no downloads and finished in
**10.688 s**. The machine had a network connection. The separate Docker
trials enforced egress denial during the study. This measures source
build setup. There is no published archive to time over a network.

```sh
LC_SETUP_TIMING=1 python3 -B packaging/install.py
./litecompute probe
python3 -B tests/contract/motion.py ./litecompute
LC_OFFLINE=1 LC_SETUP_TIMING=1 python3 -B packaging/install.py
. tests/maintenance/env.sh
make bundle
sh tests/maintenance/package.sh
```

Motion passed in two fresh libraries with the first build and again
after unpacking. The unsigned archive contained 57,559,585 bytes
(175,029,842 unpacked). Its SHA-256 was
`9fec55f99fb75214cc285c366b623da4cac59c2cc0c20b22f5d8e53daf647f8d`.
The [bootstrap test](../../tests/maintenance/compiler.py) uses temporary,
inert files. It checks interrupted extraction, modified tools, unexpected
file modes, linked files, invalid downloads and timing output.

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
