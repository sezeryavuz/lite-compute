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

## Rebuild after the provider timing checks

Two standalone, single-branch checkouts of
`6529b0065800b389409fd577ad3c5d022bd4341a` built and tested on macOS
arm64. One came from the local repository, the other from GitHub. Each
used a new home and build directories. Both completed the lint, race,
numerical, browser, package and recovery suites. The GitHub checkout
also ran the quickstart, owner pairing, restart, Motion replay and the
[separate receipt client](../../examples/receipt_client.py).

| Time, seconds | Local clone | GitHub clone |
| --- | ---: | ---: |
| Six direct archive acquisitions | 50.517 | 9.404 |
| Initial Go module stage | 2.848 | 2.711 |
| Whole initial install, including acquisition | 88.656 | 46.403 |
| Offline rebuild with local inputs | 42.300 | 31.618 |

These are individual observations under concurrent load. Network
conditions varied. The six downloaded archives totalled 135,441,540
bytes. The installed packages were 175,029,842 bytes. Both output
directories matched byte for byte, including the checksum list. Both
local rebuilds also matched. These measurements apply to the unsigned
development build.

| File | SHA-256 |
| --- | --- |
| `litecompute` | `7d5379f5844b9a8407c2fcdef9dfe09136902e3048b2790ea4683af5fa42baf5` |
| `litecompute-darwin-arm64.tar.gz` (57,560,331 bytes) | `7771a1cae7d3c7a5ad24214cea1d867d48b98b75e3f8d7e8a4745cb0b895e8ea` |
| `sbom.spdx.json` | `6fc25889fe3a068d2a388a1f8798dbc379a9b4d1bd65986e78c18c138fe5f196` |
| `provenance.json` | `52da02b1876145a8a92c89ca340ffd2aa88afc7c219a043ef030e1d66f9cd009` |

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

## Disconnected container builds

The default build at `0b8848b` stopped during numerical acquisition
after a BuildKit session error. A first attempt at `6529b00` with
network access disabled found the pinned base layers but failed during
module download. These attempts produced no candidate. The
[disconnected procedure](../operations/hosting.md#rebuild-a-container-without-network-access)
uses a prepared file proxy and local archives. Their input trees have
no user data, downloaded studies or provider configuration.

At `15bdf02e0d6d8588f8f42ef4e26e9b9c37689796` a dedicated Alpine
Linux arm64 guest with no external network device built the root
Dockerfile twice using Docker 29.10.2. The second build used
`--no-cache`. The fixed module archive held 30 files and 45,875,200
bytes. Its module contents matched the Go checksums in two independent
source checkouts. The five Linux arm64 inputs took 99,102,720 bytes as
a tar file. The separately assembled amd64 tar took 108,912,640 bytes.
Neither archive is shipped. The assembly step also matched an
independent serialization of the selected inputs. In disposable pre-commit
tests, a missing module archive, corrupted contents and a symlink in
its place each stopped the build.

| Arm64 image ID | Gzip of local Docker save, bytes |
| --- | ---: |
| `0cfe8f9a03bce19e740a04a4f03f319c43357596913e8a44a3227052e58be47b` | 92,734,158 |
| `13101c61722f6ed4aad7604a66183453304f6b8edd5f1cdacb5dfc06907a68e5` | 92,735,214 |

The [inventory check](../../tests/maintenance/image_tree.py) at `2d87dc9`
read the exports of two never-started containers. All 2,222 filesystem
entries, including paths, file contents, modes, ownership and link targets,
matched. The sum of file sizes was 284,116,885 bytes. Inventory SHA-256
was `c2afff2359f0a4769fbcf64a09efc98a72d1b1fab6860d90a10d6c86506f8af8`.
The executable was `8e6f51c4599bd6d1745e8f4bb2502429f1e72c67b2461a8303d5541bacb8bf49`.

Container creation adds mount points, including a zero-length console
and on this host an `etc/mtab` link to `/proc/mounts`. A preliminary
scanner refused these entries. The current check validates their shapes.
It excludes timestamps from comparison. The two image IDs differ.
Gzip sizes include Docker metadata, configuration and layer packaging
and can differ even with identical installed files. They do not measure
registry transfer, running memory or cloud storage. No images were
published. See the [disconnected recovery tests](disconnected.md#building-and-running-without-an-external-network).

## Matching installed files for the updated regression build

For `e48b68791fed65665018c062c3781e2d9d5a16a9`, an independent local clone
and a fresh clone of the public branch each built and rebuilt the unsigned
package on a 16 GiB Apple M1 Pro. All four builds
agreed on the following identifiers. The installed files totalled
175,049,372 bytes and the archive occupied 57,572,931 bytes.

| Output | SHA-256 |
| --- | --- |
| `litecompute` | `9ee83a920465c082304a4e430cfd2e27b3cc3d346a6e57ed94a735b6946dd858` |
| `litecompute-darwin-arm64.tar.gz` | `843155df261d7e2e8fc4ae0eabe699c9bc1af98b44bd663ec1d2d3c3f8953584` |
| `sbom.spdx.json` | `4eab4eccdca286accb5bf439028c15988773ba1ee9cc65dea4cf6dfeb9939e30` |
| `provenance.json` | `5890c7f5e8863fc91507c40b1b23fffcc44c70fa9f22ce8e225b71981ed8475c` |

On Linux amd64, [each job](disconnected.md#recovery-on-the-new-regression-implementation)
also built an image using verified local inputs with network access
disabled for build steps. The [inventory](comparison-e48b687.json)
contains the image, executable and installed file digests for all six
builds. The installed 2,225 entries agreed within each pair and between
the two jobs at `d76355c`. The executable embeds its commit ID. The
draft builds and branch build used the same tree with different IDs.

| Checkout | Ordinary compressed save bytes | Offline compressed save bytes | Installed bytes |
| --- | ---: | ---: | ---: |
| `e48b687` | 100,233,027 | 100,232,626 | 302,333,483 |
| `d76355c`, first | 100,222,762 | 100,219,934 | 302,333,483 |
| `d76355c`, second | 100,232,392 | 100,232,711 | 302,333,483 |

The two save streams have different sizes within each job. No compressed
image identity or publication follows from the file comparison. To check a
local pair, run `sh tests/maintenance/rebuild_image.sh` after the ordinary
image build and native install. To review these observations, see the
[offline verifier](exchange.md#comparing-the-same-estimates-after-the-method-change).

## Paired installations on the solver test build

The [container jobs](disconnected.md#recovery-with-the-paired-solver-test)
at `c98e63b` compared three ordinary and offline image pairs. Each
installation contained 2,225 entries totalling 302,382,635 bytes.
Compressed saves ranged from 100,237,107 to 100,251,105 bytes. Both
forms produced identical executable and installed file hashes within
each job. Both draft jobs used `be05657` and matched each other.
The branch executable differed because its build identifies the
checkout commit. The image hashes themselves differed. For the full
hashes see the [measurements](solver-c98e63b.json). Check them with
`python3 -IB tests/maintenance/solver_observations.py`.

## Clean installation after the shared unit correction

Two checkouts of each revision ran on a 16 GiB M1 Pro. One came from
local Git history and one from the public branch. Each used a new
home, a dedicated Go module directory and two Go scheduler threads.
The [rebuild test](../../tests/maintenance/rebuild.sh) made a new
checkout and repeated assembly offline from the verified inputs.
For each revision the four builds agreed on the executable, archive,
SBOM, provenance and checksum list. Both public checkouts also passed
the documented installation, loopback startup, stop and restart,
Motion replay and independent receipt check.

| Revision | Source | Downloads (s) | Go modules (s) | Total to worker probe (s) |
| --- | --- | ---: | ---: | ---: |
| `c98e63b` | Local | 3.359 | 3.661 | 41.502 |
| `c98e63b` | Public | 3.484 | 3.045 | 45.873 |
| `ba98cc4` | Local | 3.921 | 4.312 | 49.747 |
| `ba98cc4` | Public | 3.168 | 4.529 | 52.624 |

These single observations include concurrent work. The measured
download column covers six verified files totalling 135,441,540 bytes
per initial install. It excludes Git traffic and the separately timed
Go module command. Total time includes those six downloads and Go
module acquisition, excluding the initial clone. The package sizes
below are the gzip archive and the sum of extracted file sizes. Run
the [setup commands](#setup-on-apple-silicon) from an independent
checkout. The software and package lack release signatures.

| Output | `c98e63b` | `ba98cc4` |
| --- | --- | --- |
| Archive bytes | 57,582,664 | 57,597,124 |
| Extracted bytes | 175,082,428 | 175,116,525 |
| `litecompute-darwin-arm64.tar.gz` SHA-256 | `51f62f1aa09835f259967667dc069ca687895cff19ee950fdc1222ee785f5932` | `d7614075dc450ef0a44ebbf436c8e66da7c03e1a187598c15164a4556f5352fc` |
| `sbom.spdx.json` SHA-256 | `c15206629c0288de8c22f55877184ceb719c3c606c03c6a81825310fc7aa3ade` | `903f79be11d26cea79177ec743220f41ea563c7d33a9b4828a5afb261c21de21` |
| `provenance.json` SHA-256 | `1d0857f0eff5b2a9ca1f4e4eb0e5ded33642d39beb8bc67ab67b7669fbfef7e2` | `b0fa24ca6713e540cb976230c56e50a435aab64844a503cf2dd02127dc69779a` |
| Executable SHA-256 | `a77718db262bf58e5c7badadfaf32b9d6316441e7dad8d520ea798eb3788ef62` | `4dd4cafeb8d302716e0650bb94e6e561b3e1d202f7f079858b613b7e6d6c5684` |

## Linux installations at 931f417

Three standard amd64 container jobs each built from the checkout, then
rebuilt from prepared inputs without network access. All six installs
contained 2,225 entries and 302,432,860 file bytes. The compressed image
saves ranged from 100,254,366 to 100,271,935 bytes. The image IDs differed.
The two installation inventories and the two executable hashes within
each job agreed. The executable includes the revision, so the branch and
the temporary test merge have distinct checksums.

| Checkout | Installed inventory SHA-256 | Executable SHA-256 |
| --- | --- | --- |
| [Branch](https://github.com/sezeryavuz/lite-compute/actions/runs/49229591231/job/151450116030) | `1b3477d76c2e98f3c3034f71138038010e5b8a574c349787b7f81bcad5fd356a` | `4f0e84dbd949791a8e7e709572dde8c85f3579516a2917cff4ec409ddbf14524` |
| [Test merge](https://github.com/sezeryavuz/lite-compute/actions/runs/49229594976/job/151450128810) and [repeat](https://github.com/sezeryavuz/lite-compute/actions/runs/49229606527/job/151450166076) | `10e143341f2f408fc74145f980216dbe77ce720bcddc5296176a895e72ece5b0` | `178608640fdd30acf1ba83bcef61c8411e08572a3b57bf5695fca48db1b464b6` |

See the [job-level data](targets-931f417.json) and [verification
command](exchange.md#observed-library-targets-in-the-same-calculation).
These containers ran only synthetic studies.

## Rebuilding 931f417 on Apple silicon

Both standalone clones resolved to
`931f417ffe70b438afb5fe7d21b88224e74342bf`. On macOS arm64 the initial
install took 46.123 s from the local clone and 50.115 s from the public
one. The six downloads totalled 135,441,540 bytes per installation and
took 3.213 and 3.486 s. The separate Go module command took 4.227 and
3.106 s, respectively. Both steps are included in each installation time.
These timings exclude the initial clone, with other local workloads
running. Follow the [installation steps](#setup-on-apple-silicon).

Each checkout produced two matching packages. All four archives agreed
across checkouts. Each was 57,601,417 bytes compressed, with 175,133,053
bytes of extracted files. These development builds are unsigned.

| File | SHA-256 |
| --- | --- |
| `litecompute-darwin-arm64.tar.gz` | `ad6fea0430c180dc38546373c984fac633a242b9d847cbada0f417b8b45cf8e3` |
| `sbom.spdx.json` | `4d05f8bcdc8b76ec87c4d3678b6411546811c3f416afbab85f48bf231e189dba` |
| `provenance.json` | `c949988cd48e4d82ab08315f8315d142254e61c141c4beea49f96a915cfcbb5d` |
| Executable | `aefe772c84a4fc32bf47d9241cb34aa9f30244fcf8664c1a401535a740f6e53a` |

## Rebuilding ba396c7 on Apple silicon

The [setup procedure](#setup-on-apple-silicon) used separate temporary
homes for two standalone clones at `ba396c77571297cdbe33b1dfb0bee87b22c7e379`.
The macOS arm64 installation times were 36.041 s for the local clone
and 37.584 s for the public clone. Both include 135,441,540 bytes of
timed downloads (3.138 and 3.446 s) plus module setup (2.821 and
2.811 s). Other checks were running. Clone time is excluded.

The public clone also passed the README launch, interrupt, reopen and
fresh Motion check. Both builds in each clone produced identical files.
Across the clones all four unsigned archives matched at 57,625,336 bytes,
with 175,186,497 bytes of regular files before compression.

| File | SHA-256 |
| --- | --- |
| `litecompute-darwin-arm64.tar.gz` | `8c9f722c2da865ac0c79eea5d4e544ba029b49b73fa0ecd6ee9524612ef91658` |
| `sbom.spdx.json` | `2b99658c1e6a667dfba5896caed7d43d48c3fc55d03f24cdd8c9aff2930bdd00` |
| `provenance.json` | `a7cfa7b41f4ce7690c51b1f0db18024cc375e684bae0b0bd6173ba088d10cdfd` |
| Executable | `ccaf16d5f64d5bc409ef09df8d00643a1981bcc7903c08ec644968d56d5fe7b5` |

## Linux installations at ba396c7

Each Linux amd64 [container job](../../tests/maintenance/rebuild_image.sh)
built an image, then rebuilt it without external network access.
The three pairs of [installation reports](targets-ba396c7.json) each
cover 2,225 entries and 302,498,144 installed bytes per image. Every pair
matched on executable and installed inventory. All six image IDs differed.
The sizes below are compressed Docker saves in bytes.

| GitHub run | Tested commit | First | Disconnected |
| --- | --- | ---: | ---: |
| [Branch](https://github.com/sezeryavuz/lite-compute/actions/runs/49244726722) | `ba396c7` | 100,280,023 | 100,280,682 |
| [Draft update](https://github.com/sezeryavuz/lite-compute/actions/runs/49244735641) | `3d82e8c` | 100,287,876 | 100,281,397 |
| [Draft edit](https://github.com/sezeryavuz/lite-compute/actions/runs/49244753483) | `3d82e8c` | 100,290,462 | 100,288,899 |

Both synthetic merge tests used the branch tree. The test commit and
branch commit have different build IDs. Each run passed all six jobs,
including the aggregate. The [evidence check](../../tests/maintenance/target_observations.py)
rejects 24 alterations to this record, including substitution of
earlier client reports and installation sizes. The results establish
neither signatures nor byte-identical compressed images.

## Rebuilding 6b939a1 on Apple silicon

The two clean checkouts of `6b939a1c30a74189d03590ba34ca4bcf08934467`
came from a local repository and the public branch. Both
followed the [Apple silicon setup](#setup-on-apple-silicon).
The measured times below exclude cloning. Other checks shared this
16 GiB M1 Pro. Each installation downloaded 135,441,540 bytes plus
module setup.

| Checkout | Installation (s) | Downloads (s) | Module setup (s) |
| --- | ---: | ---: | ---: |
| Local | 36.324 | 3.549 | 2.511 |
| GitHub | 37.051 | 3.088 | 2.853 |

The README startup, reopen and Motion test worked on the public clone.
Two builds from each checkout produced four matching unsigned archives
of 57,634,988 bytes and 175,220,547 bytes of unpacked files. The checksums,
software inventory and provenance files also matched.

| File | SHA-256 |
| --- | --- |
| `litecompute-darwin-arm64.tar.gz` | `ec99c0909f90e4bb20d2b40f8865b43fc5d1eca82a67197a29131689f7f15d9a` |
| `sbom.spdx.json` | `366d53ca2d27d22154306748bf2f47f5c93c4c43b26bc22f73f3e29f8de3345f` |
| `provenance.json` | `9b6ab1dfafcecdf46c3bfc499e28c5042779d18c3be22b4c1667f923869a5097` |
| Executable | `3563dea8d645ee98ae04d58bc77ca8ee42a6e1b09a2db43ec69eaeda6bdbc3a3` |

## Linux installations at 6b939a1

The [installation reports](targets-6b939a1.json) cover six Linux amd64
images. Each pair had the same installed inventory and executable across
the normal and disconnected builds, with 2,225 entries and 302,515,554
installed bytes. Each Docker image ID was distinct. The compressed
Docker saves differed in size.

| GitHub run | Tested commit | First (bytes) | Disconnected (bytes) |
| --- | --- | ---: | ---: |
| [Branch](https://github.com/sezeryavuz/lite-compute/actions/runs/49254682744) | `6b939a1` | 100,292,398 | 100,299,753 |
| [Draft update](https://github.com/sezeryavuz/lite-compute/actions/runs/49254691115) | `1bedc37` | 100,296,199 | 100,288,661 |
| [Draft edit](https://github.com/sezeryavuz/lite-compute/actions/runs/49254706804) | `1bedc37` | 100,301,339 | 100,299,025 |

All six jobs in each run passed, including the aggregate. The two PR
runs checked `1bedc3726776fae8c1852fbf7df00bc474a2b304`.
The branch and test commit both used tree
`b801394c3d844a41747d472507e1e0e9dbedb59d`.
The [offline verifier](../../tests/maintenance/target_observations.py)
checks 27 alterations to the record including substitution of older
installed files. Repeat with `python3 -IB tests/maintenance/target_observations.py`.
See the [numerical comparison](exchange.md#linux-reports-at-6b939a1)
for differences between machines.

## Checking a transferred candidate

We used the [offline reader](../../packaging/verify_candidate.py) at
`28cad9677742450eea6f5556934f77bd9deb2d83` with the two independent
macOS checkouts from [6b939a1](#rebuilding-6b939a1-on-apple-silicon).
Each check took the SHA-256 of `SHA256SUMS` from the other build.
The index digest was `2ca31b8a9f0c621ac6630375c529b47d64eeca6b3a1707328d80946c05657048`.
One check used Python 3.12.8, the other 3.13.18. Both reported 16 packages,
2,162 archive entries, 57,634,988 compressed bytes and 175,220,547 installed
bytes. Checksums of all four files matched before and after reading.

On each interpreter, [negative checks](../../tests/maintenance/candidate.py)
rejected 80 changes, including edits to dependency relationships with
recomputed checksums, a claim that the build was signed, a different
executable digest, linked evidence, altered runtime files, unsafe names,
wrong modes and excess size. The check compared the runtime tree and
workers to the trusted checkout without invoking the candidate.
Follow the [verification procedure](../operations/local.md#check-a-transferred-candidate-before-extraction)
with the digest for your build. The two checkouts shared a Mac.
Independent host reproduction, provenance signatures and review remain open.

## Linux arm64 installations at 6b939a1

In the same [disconnected guest](disconnected.md#replacing-a-build-without-changing-the-study-recipes)
we rebuilt `6b939a1c30a74189d03590ba34ca4bcf08934467` from a new source
directory, the same local base images and the checked offline input
archives. No external interface or system swap was available. The
second build used `--no-cache --network none --provenance=false
--load --platform linux/arm64`, `OFFLINE=1` and the full revision.
See the [offline build instructions](../operations/hosting.md#rebuild-a-container-without-network-access).

| Build | Local image ID | Compressed export bytes |
| --- | --- | ---: |
| First | `f448e330f0d6f58ec1b5ff4b06a1e333352027609a79a8137451a2bdf0e00311` | 89,760,832 |
| Repeated | `e2fbb31bbe8c570c9f6ff1dd8677b207bacd8529e538943da897b72b99f63c05` | 89,754,295 |

The [image reader](../../tests/maintenance/image_tree.py) matched
2,222 entries, 284,322,438 installed bytes, all modes, owners, group
IDs and links. Both executable digests were
`7539b2cdcaad94d4fb10abffc730e50f06b2f7b433514e3d6857392930b85480`.
Both inventory digests were
`87122879d0ba9b28e08dd0028715d2c0f2fc85ab1ba94104151d4f95c60d095a`.
The two image exports differed. The second image passed `probe` as
UID and GID 65532 under a read-only root with no network, one CPU,
72 tasks and a 1 GiB memory limit. Docker warned that swap limits
were unavailable. The first executable also matched all [31 fresh
spill trials](performance.md#spill-on-a-dedicated-virtual-disk).

## Interruptions before the first archive

The first clean macOS build at `cc56008` stopped during TLS setup with
curl error 35 and a receive timeout. Its download directory stayed empty.
Two separate clean builds, including a new GitHub clone, completed with
the locked inputs. Each produced a 57,639,092-byte archive, 175,239,487
installed bytes, 2,162 entries and 16 recorded packages. Each checkout
verified the other build's archive offline. Both readers rejected all
80 altered inputs. Reading that evidence against a later, changed
`packaging/runtime.py` also failed provenance verification as required.

| Artifact | SHA-256 |
| --- | --- |
| Index | `8c2a373105896e8e1f09994a9393c07388489c23cde837428cf25c60da45015d` |
| Executable | `d55e6d3d476ae3fb889f204901b4b60855c883b906f24ac0c502c98204220e61` |

At `323ec9c` a new download of the pinned macOS arm64 compiler archive
verified 68,324,942 bytes. Unpacking and checking all 15,674 files
succeeded. A second check reused that same input offline. The online
transfer succeeded on the first attempt. The [interruption and retry
cases](../../tests/maintenance/transfers.py) use local doubles on
Python 3.12 and 3.13. Run these without network access.

```sh
LC_OFFLINE=1 python3 -IB tests/maintenance/compiler.py
LC_OFFLINE=1 python3 -IB tests/maintenance/transfers.py
```

The latter command covers 18 transfer cases and six scheme checks. It
exercises the exact timeout, repeated interruption, changed archives,
invalid certificates, linked destinations and a missing offline input.
See [operator guidance](../operations/local.md#if-an-archive-download-stops).

## Two rank updates on Apple silicon

A local clone and an independent GitHub clone at each revision ran
on a 16 GiB M1 Pro with two Go scheduler threads. Within each revision
the fresh builds and their offline reproductions had identical unsigned
archives, executables, inventory, provenance and checksum lists. Both
public checkouts passed the quickstart, restart, Motion replay and
independent client. Each clone ran 117 contracts at `57c1430` or
119 at `cc56008`. See the [initial interruption](#interruptions-before-the-first-archive)
before the two successful builds at the second revision.

These single observations include concurrent work. The download column
covers six files totalling 135,441,540 bytes. The total includes those
downloads and the Go module step. It excludes Git and test dependencies.
The [offline build](../../tests/maintenance/rebuild.sh) reused verified
inputs. Times end at the worker probe and exclude subsequent assembly
of the distribution archive. The hashes below identify these builds.
They do not authenticate a download.

| Revision | Source | Downloads (s) | Go modules (s) | Total to probe (s) | Offline install (s) |
| --- | --- | ---: | ---: | ---: | ---: |
| `57c1430` | Local | 3.632 | 2.486 | 37.933 | 30.826 |
| `57c1430` | Public | 3.305 | 2.552 | 34.924 | 31.136 |
| `cc56008` | Local | 3.291 | 3.012 | 38.892 | 29.948 |
| `cc56008` | Public | 3.081 | 2.975 | 38.632 | 35.271 |

| Output | `57c1430` | `cc56008` |
| --- | --- | --- |
| Archive bytes | 57,636,184 | 57,639,092 |
| Extracted bytes | 175,237,059 | 175,239,487 |
| `litecompute-darwin-arm64.tar.gz` SHA-256 | `6c4dc607219a7267dae05a33a3fdf353d2c8748e262c497542d42cce6e05cbf8` | `206e463e3fbcae4e089c91864a2f6cb607cae62fb94ead48d586e27d670a06e5` |
| `sbom.spdx.json` SHA-256 | `ff3812280670eecbd03074a0b6f847479a43cadc2ec5312a5d6924738601e667` | `fb1b37e99c9d6201349a81e0d42972b2aad353705d7447574f8349ad6cf52039` |
| `provenance.json` SHA-256 | `ed8be6e693976a7198dc3a8138a52b65a887f33dd5b33261a3d64c018215819a` | `b5997ecd6d7a24e37bcffacaaff1831569feeb219f8eddaff95920301c0bb040` |
| Executable SHA-256 | `c033565b581d444d58c31f5b6cfdfe5faba2a796570b317ddb8b510f8fdd7be0` | `d55e6d3d476ae3fb889f204901b4b60855c883b906f24ac0c502c98204220e61` |

## Two clean checkouts after the family adjustment update

On the same 16 GiB M1 Pro, one standalone checkout came from local Git
and one from the public branch at `4d0ffe1963fbf5e02f85feb3d92bea9749675522`.
Both ran 123 contract scripts. The public checkout also verified the
quickstart, restart, Motion correction, replay and independent client.
The [browser journey](../../tests/contract/browser.py) in the public
clone took 2.389 s from startup to the Motion fit, 5.525 s for Assay and
7.182 s for Factorial. These are individual observations with concurrent
tests. The same installation timing rules and 135,441,540 download bytes
apply as [above](#two-rank-updates-on-apple-silicon).

Both clean installs and their offline rebuilds produced matching unsigned
files. Each checkout checked the other archive using its own index.
The offline readers verified 2,162 entries and 16 packages, and rejected
80 alterations each. The index SHA-256 was
`b821a0c8a8e4a484f6ef4c12fe736b6db6c1c58a575740e4cc99a2b60c0f6a26`.
The hash comparison cannot establish publisher identity.

| Revision | Source | Downloads (s) | Go modules (s) | Total to probe (s) | Offline install (s) |
| --- | --- | ---: | ---: | ---: | ---: |
| `4d0ffe1` | Local | 3.197 | 2.483 | 35.576 | 32.711 |
| `4d0ffe1` | Public | 3.547 | 2.592 | 37.351 | 35.806 |

| Output | `4d0ffe1` |
| --- | --- |
| Archive bytes | 57,650,039 |
| Extracted bytes | 175,259,773 |
| `litecompute-darwin-arm64.tar.gz` SHA-256 | `1b9640d4ec08f65faca5b9f895cf97d87e73f17fac46c81d707fe11612c73f32` |
| `sbom.spdx.json` SHA-256 | `566da77eb01e9e8eeae77e17d89ebb20447ad3bcc8edb35f8daf5ccc75462253` |
| `provenance.json` SHA-256 | `6f65aece6959935ed8081ba8f9149d75594f92e422a44f60c94214ca037e817b` |
| Executable SHA-256 | `e893b90e9f0f10ee4b26162affd8497c3bef11bcbd3b88b933bc39bdc398d257` |

## Two clean checkouts after the browser job split

At `18bbfb5cba6d41eb11adca3d19991e832288ab9f` a local and a public
standalone clone each ran 129 contract scripts on a 16 GiB M1 Pro.
The 58 service, 37 browser, 23 estimator and 11 distribution scripts
passed in both. The public clone also ran the documented installation,
startup and restart, Motion correction and independent client.

| Source | Motion (s) | Assay (s) | Factorial (s) |
| --- | ---: | ---: | ---: |
| Local | 2.574 | 5.537 | 7.307 |
| Public | 2.998 | 5.422 | 7.289 |

These are [individual browser journeys](../../tests/contract/browser.py)
during concurrent tests. The setup measurements below used
[these timing rules](#two-rank-updates-on-apple-silicon). Each first
install downloaded 135,441,540 bytes plus Go modules. The offline
builds used the verified inputs again. This revision predates the
[additional numerical probe](performance.md#measuring-installation-separately).

Each clone verified the other's archive against its own unsigned index,
SHA-256 `ae457730b5297a3e8fd560adc258f9561b830133f25c7833461406ea95ffe5cb`.
Both readers checked 2,162 entries and 16 packages and refused 80 changes
each. The checks establish identical content for these builds. They do
not establish publisher identity.

| Revision | Source | Downloads (s) | Go modules (s) | Total to probe (s) | Offline install (s) |
| --- | --- | ---: | ---: | ---: | ---: |
| `18bbfb5` | Local | 3.181 | 2.839 | 41.354 | 35.425 |
| `18bbfb5` | Public | 2.825 | 2.550 | 44.959 | 34.259 |

| Output | `18bbfb5` |
| --- | --- |
| Archive bytes | 57,660,599 |
| Extracted bytes | 175,309,309 |
| `litecompute-darwin-arm64.tar.gz` SHA-256 | `a022a3ce537e77bc83a4f4ce61c9710a110044c6cdfd66bf1141799303c48371` |
| `sbom.spdx.json` SHA-256 | `a251452260e55015ea74b81f835cd763ec221ace3fc90b029abece2263c5bea0` |
| `provenance.json` SHA-256 | `1dfa1f1620788c0a6008f8836f591076e55dca12832d11c2382b76c9bf8d02d8` |
| Executable SHA-256 | `2d94dfc3c2da44d58109f29e10ee1a8b61502f32f55428e7f854435246d3e42c` |

## Verifying the installed tree and calculation in a disconnected guest

The Linux arm64 guest had three virtual CPUs, 4 GiB of RAM, loopback
only, no route and no swap. Docker 29.10.2 and Buildx 0.39.1 used
the same digest-pinned bases and local input archives for both builds
of `d0c93c527de9ea90d5c073462efa43cab2d60363`. We started
each build in a new directory, without build cache or network access.
See [offline image construction](../operations/hosting.md#rebuild-a-container-without-network-access).

| Build | Local image ID | Compressed export bytes |
| --- | --- | ---: |
| First | `adf75738b7037e610e8131e483655f68fe7b484d5f15eae26c50a8bf9c519c8b` | 89,809,864 |
| Repeated | `c4ffe72fa67c800a83fabadb2bf6ad509a609cd104bfcc8837c240fb04ba25a4` | 89,810,286 |

Both exports were below 300 MiB. They differed in bytes. The
[installed tree comparison](../../tests/maintenance/image_tree.py)
matched 2,222 entries and 284,394,928 regular file bytes, including
the executable, permissions, ownership and symlink targets.
The executable SHA-256 was
`e1e433f7b7c86bf4ac266528f21c641223198c7bdc5ef4765a1cf623fd140a5b`.
The inventory SHA-256 was
`7977948308d5039ac4da29e2cc7b0ef520503c72ffbe27131a6830e8e5b8fc38`.
The two independent `probe` invocations succeeded.

### Scratch reserve and the numerical check

The [container test](../../tests/maintenance/image_probe.py) at
`c297bcbebacec1ed93e5abf7bca7faab19918306` ran against
`6cd644f6d76a1027c7f0c9386d07f4c232369ea8`, local image
`7ad12ca910a6d060cb85b809470064d07ffd594e4a6730b1fc69634528da5bd7`.
Its first version stopped during inspection because the Docker API
omitted `Volumes` on an image with no declared volume. The corrected
test checks JSON configuration and refuses any volume declaration,
wrong user or different entrypoint before running the image by digest.

All three runs used the same non-root image, a read-only filesystem,
no data volume, no network, no capabilities, no privilege escalation,
one CPU, 72 tasks and a 1 GiB memory limit. Each used a fresh tmpfs
with execution disabled. Docker could not limit swap separately.
The guest had no swap devices. On a host with swap the same warning
would fail this test.

| Scratch capacity | Command | Observed outcome |
| --- | --- | --- |
| 64 MiB | `probe` | Successful containment check |
| 512 MiB | `probe --numerics` | Refused to use the protected reserve |
| 528 MiB | `probe --numerics` | Seven observations, B minus A = 2 mg/L, df = 5 |

Run `python3 -IB tests/maintenance/image_probe.py lite-compute-dev:6cd644f`
on the isolated Docker host with that locally built tag. Without an
argument, the script checks 14 invalid image identities and 19 incorrect
process outcomes, including extra output. These are local tests. No
published image or live hosting environment was used.

## Clean installs and the browser import failure

The public macOS arm64 clone passed the default loopback quickstart,
stop and restart, Motion replay and scoped client comparison. Both
installations ran on a 16 GiB M1 Pro with separate temporary directories.
The builds finished before the full study suites.

On all three standard Linux runners, the browser job stopped importing
a Python helper for the join and pivot exercise. The scientific reference
and the contract had the same module name. Earlier loading of the
scientific directory changed the resolution order. Each required check
failed. The [branch run](https://github.com/sezeryavuz/lite-compute/actions/runs/49325525688)
retains the job conclusions. `2eea54e` separates reference module names
from contract names and tests the collision. The software build and
the ability to run every test are separate checks.

Each clean Mac checkout also stopped in `matching_browser.py`. The
first 128 of 136 scripts passed. The import failed before that script
could exercise the application. The final seven did not run. Both
first installs and both offline rebuilds had already finished.

Each clean install of `f89b778ad2db31765689aecc9f948ae85cdd2b9c`
downloaded 135,441,540 bytes for the toolchain and runtime input
archives. Go module setup is timed separately. The numerical probe
is included in total installation time. Durations are wall seconds.

| Source | Downloads | Go modules | Probe | Install | Offline install |
| --- | ---: | ---: | ---: | ---: | ---: |
| Local | 4.010 | 2.941 | 19.738 | 55.089 | 50.657 |
| Public | 2.997 | 2.628 | 19.118 | 51.094 | 52.690 |

| Output | `f89b778` |
| --- | --- |
| Archive bytes | 57,695,820 |
| Extracted bytes | 175,392,653 |
| `litecompute-darwin-arm64.tar.gz` SHA-256 | `ea1b2d597dfe4fc9a3245691eec67f958a0ca5411f4352430d80a352190e81ae` |
| `sbom.spdx.json` SHA-256 | `7b63aff2c30d13fb3c41d4c7384b9bf2c0d01404f2f1e35f7c92e909a9360671` |
| `provenance.json` SHA-256 | `8c83e0a373912718feb0c95b3d0961d228130058aea9c76b317e49ddeb11baf7` |
| Executable SHA-256 | `106d20c0a7d722bb16b7e74819335c8c9a7000883f4f5f07db522cd0894cbfd7` |
| `SHA256SUMS` SHA-256 | `ca9dd05d0101eba4b34c161371c920c9c4e47cd7d239167a0e55e509ab02c466` |

The two offline rebuilds matched the original builds. For each checkout
we supplied the checksum index digest from the other and ran
`packaging/verify_candidate.py` and `tests/maintenance/candidate.py`.
Both verified 2,162 archive entries and 16 SPDX packages and refused
80 deliberate alterations each. These archives are unsigned.

## Two further offline builds on Linux arm64

We repeated the [disconnected procedure](#verifying-the-installed-tree-and-calculation-in-a-disconnected-guest)
on `723be15e57fd389b60b3c48611126fa7567ba9ed`. Both fresh
directories used the same 613 tracked files selected for the build
and contract tests, with identical verified build inputs. Buildx used no network or build cache. The guest had
loopback only, no route and no swap.

| Local image ID | Compressed export bytes |
| --- | ---: |
| `224f3528a73b0d36e4c8c5027309529be50dabd9174b449325d7f97c551b7a95` | 89,815,163 |
| `c48cf69f52c740ddcfa68014b64c455c8a46ecb8ca165b18d7bc3b43a49f151b` | 89,818,803 |

The image IDs and compressed sizes differed. Both installed trees
contained 2,222 entries and 284,460,464 regular file bytes. The
[comparison](../../tests/maintenance/image_tree.py) reported the same
inventory SHA-256 `30f3dfcab3f3bb8f93e41d42ad0eb7dd7e50e213654b419ca24068b815ae9fd1`
and executable SHA-256 `e4a2b1f6de4dd118abaea614588c6ad323ddfc7579d9e3f5ab72605bbce7578a`.
Both passed the [three container checks](#scratch-reserve-and-the-numerical-check)
under the same restrictions. Each refused numerical work at 512 MiB of
scratch and returned the expected seven-observation Welch comparison
at 528 MiB. No image was published.

## Verifying the original reader on Linux arm64

We used the [same disconnected build procedure](#two-further-offline-builds-on-linux-arm64)
at `3fdeddcf4b17524b465f40c393a8375a4c44b9cf`. The coordinator
checks the original's type, link count, file identity, byte count and
digest before starting validation or a replay read. On Linux it can
advise the kernel that clean pages of an original at least 32 MiB long
are no longer needed when that read ends. Admission still charges
the full request. The advice is optional and cannot erase saved data.

| Local image ID | Compressed export bytes |
| --- | ---: |
| `02098906329fdb1a1f45dd2e513fb22ac791a44c4d1e3d42b925520b120bd7a7` | 89,831,635 |
| `4da6456457aecd1838ece705b8a9ac573d4f0303a415a37cec2ceb104931a1f5` | 89,832,367 |

Both filesystems had 2,222 installed entries and 284,460,464 bytes
of regular files. The inventory SHA-256 was
`6ddd4b0cb3db87550b6a06fd21d3163fe386e315368c37ca960cc4a9206e2888`
and the binary SHA-256 was
`ec38fc8b1b6c1ff33e3f028698b5731b7d77bcc7511243897f162449f1d9a5fc`
on both. Each image proved isolation, refused calculation with only
512 MiB of scratch volume and passed the synthetic Welch check at
528 MiB. As before, Docker reported unavailable swap control. The
guest had no swap devices.

We cross-compiled the Go catalogue tests on macOS arm64 and executed
them on Linux arm64 in a non-root container with one CPU and 1 GiB.
All five [original read](../../internal/catalog/original_test.go)
and staging tests passed. They checked 65 MiB plus 17 bytes through
interruption, corruption, symbolic and hard links, and window boundaries.

```sh
go test -count=1 -run 'Test(OriginalRead|StagedPages|StagingBoundaries)' ./internal/catalog
```

Using the [container recipe](disconnected.md#repeat-one-script)
on the first image, the following 16 scripts passed in 152 wall
seconds. Each had a private temporary directory and no external
network. This subset tests the new reader and the provider changes.
It does not repeat all 97 cases at this revision.

* `motion`, `interface`, `validation`, `replay` and `exchange_check`
* `providers`, `provider_access`, `provider_metadata`, `provider_settings`,
  `provider_sharing`, `provider_late` and `provider_quarantine`
* `recovery`, `damage`, `upload_crash` and `private_replay`

## Clean installs after the browser test correction

Two clean checkouts at `723be15` ran on a native M1 Pro. One was cloned
locally, the other from the public development branch. Each ran
`python3 -B packaging/install.py` followed by the [maintenance checks](../maintenance/README.md)
and `sh tests/maintenance/studies.sh`. The latter command stops at the first
unsuccessful script. All 63 REST, 23 estimator, 11 distribution and 43 browser
scripts finished successfully in each checkout, including the [join and pivot
browser script](../../tests/contract/matching_browser.py). The public
checkout also completed the documented local start and offline client replay.
Retain the [earlier import failure](#clean-installs-and-the-browser-import-failure)
as evidence of the change. This result applies to native arm64 macOS.
The separate [container trials](disconnected.md) cover other systems.

Each clean install of `723be15e57fd389b60b3c48611126fa7567ba9ed`
downloaded 135,441,540 bytes for the toolchain and runtime input
archives. Go module setup is timed separately. The numerical probe
is included in total installation time. Durations are wall seconds.

| Source | Downloads | Go modules | Probe | Install | Offline install |
| --- | ---: | ---: | ---: | ---: | ---: |
| Local | 3.132 | 3.758 | 22.677 | 70.540 | 47.109 |
| Public | 2.892 | 3.420 | 19.373 | 61.121 | 49.073 |

| Output | `723be15` |
| --- | --- |
| Archive bytes | 57,704,658 |
| Extracted bytes | 175,425,693 |
| `litecompute-darwin-arm64.tar.gz` SHA-256 | `38e6140cba9977ea6406d473130d615ded7b00fbb51943fb749d5d6f1ab0a9ea` |
| `sbom.spdx.json` SHA-256 | `ba1c0055c5014050c9cdaafce8b670b89470a9a41d8082ec0eecdb0f36301998` |
| `provenance.json` SHA-256 | `c5deeedd28e1b2233d5c9c0cd09b0248989092cdeba3c931b8a8c484ef721cd5` |
| Executable SHA-256 | `ef7e96e120f5fb7d3bb1561c4650da017b00c10dd0bdda5bf6ddbfdcf3506e7a` |
| `SHA256SUMS` SHA-256 | `f1020a5487d5d746c1090e5d88ff43d38e97369124ec4f7c5020776a684ee09b` |

The two offline rebuilds matched the original builds. For each checkout
we supplied the checksum index digest from the other and ran
`packaging/verify_candidate.py` and `tests/maintenance/candidate.py`.
Both verified 2,162 archive entries and 16 SPDX packages and refused
80 deliberate alterations each. These archives are unsigned.

## Offline builds with diagnostic pages

At `8a8929075b0b022dc390ef0e37a1f3bcb488c44c` we staged
618 tracked inputs for the [disconnected procedure](#verifying-the-installed-tree-and-calculation-in-a-disconnected-guest)
and contract tests. Both fresh, uncached arm64 builds produced the
same executable and installed files. The Docker exports differed.

| Local image ID | Compressed export bytes |
| --- | ---: |
| `836cc81a73754003d2dba1c5549ae091f60b3f4da0f5a4b75559eafa803eb239` | 89,834,017 |
| `48219525ea156c22a4e1af05f5646bf3b2849a296a4f99d4ca2c9db818096932` | 89,845,100 |

The inventory covered 2,222 entries and 284,526,000 regular file bytes.
Its SHA-256 was `2123e082f11dc4d13f31697b8385d8acef03f71bd5ae4122465bde11b83c1a7f`.
The executable SHA-256 was `611aa2ca34a10faf5c4e5a28003aae1727d405b1bb6f8c0817b51f24a6fdb6c8`.
Each [container check](#scratch-reserve-and-the-numerical-check) verified
isolation, a protected reserve refusal at 512 MiB and a synthetic Welch
fit at 528 MiB. The guest had no swap. Docker could not apply a separate
swap limit.

We also cross-compiled the Go tests on macOS arm64. All 37 top-level
catalogue tests and 44 API tests ran and passed on Linux arm64. Each
test program ran separately as UID 65532 in a read-only container
using the earlier `723be15` filesystem with one CPU, 1 GiB and no
network. These results cover the test programs built from `8a89290`.
For the service itself, use the first new image above.

```sh
mkdir -p build
for suite in catalog api
do
    CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go test -c -trimpath \
        -mod=readonly -buildvcs=false -o "build/$suite.test" "./internal/$suite"
done
```

Run each program on the target with `-test.v -test.count=1 -test.timeout=160s`.

## Offline builds with corrected decimals

At `5cd82433b4cb29a7850dba7eaaffa7173e0f55e5` we staged 620
tracked inputs for the same [procedure](#verifying-the-installed-tree-and-calculation-in-a-disconnected-guest)
and tests. Both uncached Linux arm64 builds passed the isolation probe,
the 512 MiB refusal and the 528 MiB Welch check. The guest had no swap.

| Local image ID | Compressed export bytes |
| --- | ---: |
| `aae2e8aa02b98ad15bb1598fba00647e01822b25b1ad58f7355f2522629c23e2` | 89,840,652 |
| `d600cd381764ac5e7098ad43aa88eac9ea993fef5a00fa77fc3ac51fe226846c` | 89,844,914 |

Both installed trees had 2,222 entries and 284,526,313 regular file
bytes. The inventory SHA-256 was
`0f9ffbec148a88fc4c84fde657c0d4f3ecc321184294e5373092bd539ee2a173`.
Both executables had SHA-256
`f765ca96a5a10c9464dfd73d4d4778bb460dbc7370dac28dad8842db718699c5`.
The exports differed.

We cross-compiled eight Go test programs on macOS arm64 and checked their
digests before transfer and execution. Each ran separately on Linux arm64
in a read-only container from the first image with one CPU, 1 GiB,
UID 65532 and no network. The following commands build the programs.

```sh
mkdir -p build
for pkg in cmd/litecompute internal/api internal/catalog internal/exact \
    internal/model internal/provider internal/runner internal/verification
do
    CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go test -c -trimpath \
        -mod=readonly -buildvcs=false -o "build/${pkg##*/}.test" "./$pkg"
done
```

Keep the same package directories on the target with `testdata/motion.json`,
`testdata/vectors.json`, `testdata/worker-cores.json` and
`web/examples/motion.csv` in their original relative locations.
Run each test binary from its package directory with
`-test.v -test.count=1 -test.timeout=180s` and a private writable
`/tmp`. The first counter expected six top-level results for `exact`
and flagged a seventh. That entry was `FuzzParser` with one seed.
After correcting the count we repeated the full run and compared
every name in both logs with the source. All 166 tests and the seed
passed each time with zero skips. Only the seed ran, without a fuzzing
campaign.

## Offline builds with field annotations

For `06b88314580e01d53b50bef65be5450a18350af2` we staged
623 tracked files for the [two builds and checks](#verifying-the-installed-tree-and-calculation-in-a-disconnected-guest).
Both builds ran from separate clean directories on the Linux arm64
guest with no network route, no swap and no build cache reuse.
Both passed the worker isolation checks, refused at 512 MiB and ran
the synthetic Welch study at 528 MiB.

| Local image ID | Compressed export bytes |
| --- | ---: |
| `a888edc4c0a01b88cda99b88da6f768b63468bf5aa0ec2a694a1c07719a12960` | 89,852,435 |
| `45ce65a4ff5058561e724d82ebd34e38d61e0bb7da7f11be4a427c06f49e7de3` | 89,844,966 |

The Docker exports differed. The installed trees matched across all
2,222 entries with 284,527,867 regular file bytes. The inventory SHA-256 was
`a4e665a0ad3aeddd60dd5596ec28833e1ff8fd136c7bea74d36c125efc6a29c7`
and the executable SHA-256 was
`32c048d0f6239c3e6a97eace103a57c77125e0cfe1fa847b4e0a03af5cd486b1`
in both images.

We repeated the [Go test procedure](#offline-builds-with-corrected-decimals)
with the first image. The eight programs were cross-compiled on Apple
silicon. Their hashes matched before and after transfer. The Linux
results matched the source inventory by name. All 169 tests and the
single parser seed passed with no skips. Each container used one CPU,
1 GiB, a read-only root and UID 65532.

The [receipt example](../../examples/receipt_client.py) and two
corresponding scripts changed after this build. We checked that the
application inputs were unchanged, mounted just these three newer
files from `73ad7e639c2611ce8e73ba58bfc58673c8d9096a` over the
earlier test inputs, read-only, and verified the SHA-256 of each file.
`consumer.py` passed both Motion checks, a corrected value, a new
unit, flat and rounded fits, 20 concurrent retries, scope restrictions
and the service outage. `receipt_checks.py` accepted 868 independently
calculated fits, refused four requests locally and rejected 60 faulty
responses. Both scripts used isolated Linux containers with the same
limits. The tests ran with no route to any provider.
