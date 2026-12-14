"""Test the installed image and its protected scratch reserve, without library access."""

# SPDX-License-Identifier: Apache-2.0
import re
import secrets
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

answer = b"Synthetic Welch check passed. Seven observations gave B minus A = 2 mg/L and df = 5.\n"
refusal = b"calculation check needs private scratch with the protected reserve\n"
swap_warning = (
    b"WARNING: Your kernel does not support swap limit capabilities "
    b"or the cgroup is not mounted. Memory limited without swap.\n"
)
cases = {
    64: (0, b"", b""),
    512: (1, b"", refusal),
    528: (0, answer, b""),
}


def identity(tag, inspect):
    if not re.fullmatch(r"lite-compute-dev:(?:offline-|repeat-)?(?:[a-f0-9]{7}|[a-f0-9]{40})", tag):
        raise ValueError("Expected a local development image")
    report = inspect(
        [
            "docker",
            "image",
            "inspect",
            "--format",
            "{{.Id}} {{.Config.User}} {{json .Config.Entrypoint}} {{json .Config.Volumes}}",
            tag,
        ]
    )
    match = re.fullmatch(
        rb'(sha256:[0-9a-f]{64}) 65532:65532 \["/app/litecompute"\] (null|\{\})\n',
        report,
    )
    if not match:
        raise ValueError("Unexpected image identity, user, entrypoint or volumes")
    return match[1].decode()


def verify(size, status, out, err, no_swap):
    warning = err.startswith(swap_warning)
    if warning and no_swap:
        err = err[len(swap_warning) :]
    if (status, out, err) != cases[size]:
        # Never print untrusted process output.
        raise ValueError(f"Unexpected probe result at {size} MiB")
    return warning


def exercise(tag):
    ref = identity(tag, subprocess.check_output)
    for size in cases:
        name = "lite-compute-dev-probe-" + secrets.token_hex(8)
        options = [
            "docker",
            "run",
            "--pull=never",
            "--rm",
            "--name",
            name,
            "--network=none",
            "--cpus=1",
            "--memory=1g",
            "--pids-limit=72",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--read-only",
            "--tmpfs",
            f"/tmp:rw,noexec,nosuid,nodev,size={size}m,mode=1777",
            ref,
            "probe",
        ]
        if size != 64:
            options.append("--numerics")
        with TemporaryDirectory(prefix="lite-compute-dev-probe-") as scratch:
            cid = Path(scratch) / "container"
            options[2:2] = ["--cidfile", str(cid)]
            try:
                p = subprocess.run(options, stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
            except subprocess.TimeoutExpired:
                # Only the ID written for this invocation may be interrupted.
                own = cid.read_text().strip() if cid.is_file() else ""
                if re.fullmatch("[a-f0-9]{64}", own):
                    subprocess.run(["docker", "kill", own], capture_output=True, timeout=15)
                raise SystemExit("Container probe timed out") from None
        swaps = Path("/proc/swaps")
        no_swap = (
            swaps.is_file() and swaps.read_bytes().split() == b"Filename Type Size Used Priority".split()
        )
        if verify(size, p.returncode, p.stdout, p.stderr, no_swap):
            print("Swap limit unavailable. No swap enabled on this test host.")
    print("Image isolation, reserve refusal at 512 MiB and synthetic Welch fit at 528 MiB passed")


def controls():
    name = "lite-compute-dev:offline-" + "a" * 40
    digest = "sha256:" + "b" * 64
    report = digest.encode() + b' 65532:65532 ["/app/litecompute"] null\n'
    assert identity(name, lambda _: report) == digest
    canary = b"private-synthetic-value"
    for size, (code, out, err) in cases.items():
        assert not verify(size, code, out, err, False)
        assert verify(size, code, out, swap_warning + err, True)
        for fault in [
            (1 - code, out, err, True),
            (code, out + canary, err, True),
            (code, out, err + canary, True),
            (code, out, swap_warning + err, False),
            (code, out, 2 * swap_warning + err, True),
        ]:
            try:
                verify(size, *fault)
            except ValueError as exc:
                assert canary.decode() not in str(exc)
            else:
                raise AssertionError("Incorrect calculation result accepted")
    for size, result in [(512, cases[64]), (528, cases[64]), (528, cases[512]), (512, cases[528])]:
        try:
            verify(size, *result, True)
        except ValueError:
            continue
        raise AssertionError("A silent or inappropriate probe passed")
    for tag, data in [
        ("--help", report),
        ("lite-compute-dev:latest", report),
        (name, report.replace(b"65532:65532", b"0:0")),
        (name, report.replace(b"null", b'{"/data":{}}')),
        (name, report.replace(b"litecompute", b"other")),
        (name, report + canary),
    ]:
        try:
            identity(tag, lambda _: data)
        except ValueError:
            continue
        raise AssertionError("Invalid image accepted")
    print("Six invalid image identities and 19 probe mismatches refused")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        controls()
    elif len(sys.argv) == 2:
        exercise(sys.argv[1])
    else:
        raise SystemExit("Expected one local image")
