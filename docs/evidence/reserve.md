# Keeping 512 MiB free

The small profile protects 536,870,912 bytes for the host. We tested
the last block on a disposable 4 KiB ext4 filesystem. The first run
[found a write past the limit](reserve-4ed61ad.jsonl). At exactly
512 MiB free, the backup refused and the separate `controls` command
still created a file. Free space fell to 536,866,816 bytes.

A separate local regression on `0998ada` reproduced that write by
raising the configured reserve. It also showed that writing controls
inside the library was possible. An attempted restore into an alias of
the backup's objects directory changed the source and invalidated it.
All data in these tests is synthetic.

At `aa13a37d026b92c17c2576fd210b69cc505f54d1` three [identical
observations](reserve-aa13a37.jsonl) included these results.

| Free before the operation | What happened |
| --- | --- |
| 536 MiB | Preview refused before allocating scratch. There was 16 MiB left after the host reserve and control allowance. |
| 520 MiB | Twenty-five draft requests returned `DISK_RESERVE` without growing the catalogue. Export and a confirmed deletion succeeded. |
| 512 MiB + 4,096 bytes | Liveness and readiness returned 200. |
| 512 MiB | Readiness stayed at 200. Backup, controls, restore and migration each refused without creating the requested output. |
| 512 MiB − 4,096 bytes | Readiness returned 503 and liveness returned 200. A saved run and its existing receipt still matched. |
| Padding released | Verified the snapshot after three refused aliases. Applied migration, restored the saved run and reopened and replayed the original. |

In each of the last three pressure states, reads and receipt bytes
were checked without a change in free space. The pressure came from
a separate temporary file allocated by the test. It held the service
below reserve for the last readiness check. The earlier controls defect
and the injected shortage are separate events.

## Repeat the check

Use a disconnected, disposable Linux arm64 VM with no swap. Keep Docker
storage and the checkout on **another disk**. Attach a dedicated empty
ext4 volume at `/study` with 4 KiB blocks, 3–4 GiB usable before the
test and no more than 4 GiB total. Never use a workstation data volume.
The guest must contain no other workloads or nested mounts. The test
will allocate nearly all free space **on that test volume** and stop if
the boundary cannot be reached precisely. It never formats or unmounts a disk.

Load the reviewed offline image in that guest and use the corresponding
source checkout. Our image had ID `sha256:0440bba5b02a268b3474a8c08be4be98f193cf692fd231dcb31e0237ab3c7419`.
An independent rebuild may have a different image ID. Inspect the
input revision, installed files, image architecture and mounts first.
Run as the disposable guest administrator, from that checkout.

```sh
set -eu
test "$(wc -l </proc/swaps)" = 1
grep -q '^[^ ]* /study ext4 ' /proc/mounts
test "$(stat -c %d /study)" != "$(stat -c %d .)"
test "$(stat -c %d /study)" != "$(stat -c %d "$(docker info -f '{{.DockerRootDir}}')")"
test -z "$(docker ps -q)"
image=lite-compute-dev:aa13a37
docker image inspect --format '{{.Id}} {{.Architecture}}' "$image"
trial=/study/lite-compute-dev-reserve
mkdir -m 700 "$trial"
printf '%s\n' 'lite-compute-dev disposable reserve trial' > "$trial/synthetic-only"
chown 65532:65532 "$trial"
docker run --rm --pull=never --name lite-compute-dev-reserve \
  --network=none --cpus=1 --memory=1g --pids-limit=72 --user=65532:65532 \
  --read-only --cap-drop=ALL --security-opt=no-new-privileges \
  --tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777 \
  --workdir=/trial --entrypoint=/app/python/bin/python3 \
  --mount "type=bind,src=$trial,dst=/pressure" \
  --mount "type=bind,src=$PWD/tests,dst=/trial/tests,readonly" \
  --mount "type=bind,src=$PWD/testdata,dst=/trial/testdata,readonly" \
  --mount "type=bind,src=$PWD/migrations,dst=/trial/migrations,readonly" \
  --mount "type=bind,src=$PWD/web,dst=/trial/web,readonly" \
  -e LC_ISOLATED_VM=1 "$image" -B /trial/tests/performance/free_disk.py
rm "$trial/synthetic-only"
rmdir "$trial"
```

Our runs mounted the required test subdirectories and the script
individually. A fourth run used the command above with the full test tree.
After the image ID and architecture line, all 14 records matched the
saved probe output byte for byte. All inputs were read-only. Docker warned that the kernel
lacked swap limit support. The VM's swap list contained only its header.
The [probe](../../tests/performance/free_disk.py) requires a separate
mount, explicit opt-in, the sentinel as its only entry, a dedicated UID,
zero non-loopback interfaces and enabled assertions. No service handles,
host paths or input rows appear in the observation files.

Run `python3 -IB tests/maintenance/evidence.py` on the observations.
It checks each expected status, identity and byte boundary and tests
one changed field in each of 22 records. The new output file had
SHA-256 `21c0422d5b900186f4eb5b7cb8779f26eb5448b183a6980b9706daaa58ec93e0`
in all three runs. These are process and capacity tests. A power loss,
a malicious administrator racing path resolution, a failed device and
the target host's filesystem remain outside this measurement.

## Repeating the boundary on the field annotation build

The [first Linux arm64 image](rebuild.md#offline-builds-with-field-annotations)
at `06b88314580e01d53b50bef65be5450a18350af2` passed three repetitions
of the procedure above. Use its image in place of `lite-compute-dev:aa13a37`
and the corresponding test files. We used a dedicated ext4 disk,
UID 65532, one CPU and a 1 GiB service limit. As before, swap was
absent even though Docker could not enforce a separate swap limit.

The [14 readings](reserve-06b8831.jsonl) matched byte for byte on all
three runs. SHA-256 was
`c29695b146ff7b3ef93dbfd758e4c6f2421d670b0a593ea3d32295fc94b068be`.
Only the initial and final free space differed from the earlier
successful build. The new readings were 3,360,718,848 and
3,360,722,944 bytes. Readiness, liveness, the 25 rejected uploads,
all four maintenance refusals, reads, receipt and replay checks
behaved as in the table. Each run released its temporary allocation.
The offline verifier checks all three files by SHA-256, retains the
earlier failed controls case and rejects 36 altered records.
