# SPDX-License-Identifier: Apache-2.0
"""Mandatory confinement before opening a study or decoding worker requests."""

import ctypes as C
import json
import os
import platform
import resource
import signal
import socket
import stat
import sys
import threading

lib = C.CDLL(None, use_errno=True)


def require(ok):
    if not ok:
        raise RuntimeError("isolation unavailable")


def supervise(profile):
    """Require the parent binding before importing a reader or a numerical library."""
    require(os.environ.get("LC_SUPERVISOR") == str(os.getppid()))
    if sys.platform == "linux":
        death = C.c_int()
        require(lib.prctl(2, C.byref(death), 0, 0, 0) == 0 and death.value == signal.SIGKILL)
        return
    require(sys.platform == "darwin" and os.environ.get("LC_PARENT_FD") == "3")
    require(stat.S_ISFIFO(os.fstat(3).st_mode))
    os.set_inheritable(3, False)
    # The OS wall timer still applies when native code delays a Python
    # thread. Keep its default terminating disposition and never dump.
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, [signal.SIGALRM])
    signal.alarm({"large": 600, "laptop": 120, "small": 90}[profile])


def watch_parent():
    if sys.platform != "darwin":
        return
    ready = threading.Event()

    def watch():
        ready.set()
        try:
            os.read(3, 1)
        finally:
            os._exit(76)

    threading.Thread(target=watch, daemon=True).start()
    require(ready.wait(1))


def process_limits(membership):
    """DuckDB reads two limits in this process's unified cgroup, even on a laptop."""
    require(len(membership) <= 4096 and membership.endswith(b"\n") and membership.count(b"\n") == 1)
    require(membership.startswith(b"0::/"))
    relative = membership[4:-1].decode("ascii")
    require(all(32 <= ord(c) < 127 for c in relative))
    if relative:
        require(all(s not in {"", ".", ".."} for s in relative.split("/")))
    return tuple(os.path.join("/sys/fs/cgroup", relative, item) for item in ("cpu.max", "memory.max"))


def linux(inputs, runtime, scratch):
    # Landlock ABI 3 includes file truncation. No creation of links, devices,
    # sockets, FIFOs or executable files in writable space.
    class Rules(C.Structure):
        _fields_ = [("fs", C.c_uint64)]

    class Path(C.Structure):
        _pack_ = 1
        _fields_ = [("access", C.c_uint64), ("fd", C.c_int)]

    abi = lib.syscall(444, 0, 0, 1)
    require(abi >= 3)
    rules = Rules((1 << 15) - 1)
    fd = lib.syscall(444, C.byref(rules), C.sizeof(rules), 0)
    require(fd >= 0)

    def add(name, flags):
        path = os.open(name, os.O_PATH | os.O_CLOEXEC)
        try:
            rule = Path(flags, path)
            require(lib.syscall(445, fd, 1, C.byref(rule), 0) == 0)
        finally:
            os.close(path)

    read = 1 << 2
    for name in inputs:
        add(name, read)
    with open("/proc/self/cgroup", "rb") as current:
        limits = process_limits(current.read(4097))
    for fixed in ["/proc/self/cgroup", "/proc/meminfo"]:
        add(fixed, read)
    # No permission on the directory, ancestors, siblings or other controls.
    for fixed in limits:
        if os.path.isfile(fixed):
            require(os.path.realpath(fixed) == fixed)
            add(fixed, read)
    add(runtime, read | (1 << 3))
    add(scratch, sum(1 << i for i in [1, 2, 3, 4, 5, 7, 8, 14]))
    require(lib.prctl(38, 1, 0, 0, 0) == 0)
    require(lib.syscall(446, fd, 0) == 0)
    os.close(fd)

    # Classic BPF. Only file and memory operations, timers and synchronization.
    # In particular no exec, clone, process inspection, networking or io_uring.
    if platform.machine() == "aarch64":
        arch, seccomp = 0xC00000B7, 277
        numbers = (
            17,
            23,
            24,
            25,
            29,
            34,
            35,
            38,
            43,
            44,
            45,
            46,
            48,
            49,
            56,
            57,
            61,
            62,
            63,
            64,
            65,
            66,
            67,
            68,
            69,
            70,
            73,
            78,
            79,
            80,
            82,
            83,
            93,
            94,
            98,
            99,
            101,
            113,
            114,
            123,
            124,
            132,
            134,
            135,
            139,
            153,
            160,
            163,
            165,
            169,
            172,
            174,
            175,
            176,
            177,
            178,
            179,
            214,
            215,
            216,
            222,
            226,
            227,
            232,
            261,
            276,
            278,
            291,
            293,
        )
    elif platform.machine() == "x86_64":
        arch, seccomp = 0xC000003E, 317
        numbers = (
            0,
            1,
            2,
            3,
            4,
            5,
            6,
            7,
            8,
            9,
            10,
            11,
            12,
            13,
            14,
            15,
            16,
            17,
            18,
            19,
            20,
            21,
            24,
            25,
            26,
            28,
            32,
            35,
            39,
            60,
            63,
            72,
            73,
            74,
            75,
            76,
            77,
            78,
            79,
            82,
            83,
            84,
            87,
            89,
            96,
            97,
            98,
            99,
            102,
            104,
            107,
            108,
            131,
            137,
            138,
            158,
            186,
            202,
            204,
            217,
            228,
            229,
            231,
            257,
            258,
            262,
            263,
            264,
            267,
            269,
            271,
            273,
            292,
            302,
            316,
            318,
            332,
            334,
        )
    else:
        raise RuntimeError("unsupported architecture")

    class Insn(C.Structure):
        _fields_ = [("op", C.c_ushort), ("yes", C.c_ubyte), ("no", C.c_ubyte), ("n", C.c_uint)]

    class Program(C.Structure):
        _fields_ = [("length", C.c_ushort), ("code", C.POINTER(Insn))]

    code = [Insn(32, 0, 0, 4), Insn(21, 1, 0, arch), Insn(6, 0, 0, 0x80000000), Insn(32, 0, 0, 0)]
    for n in numbers:
        code.extend([Insn(21, 0, 1, n), Insn(6, 0, 0, 0x7FFF0000)])
    code.append(Insn(6, 0, 0, 0x50001))
    filters = (Insn * len(code))(*code)
    program = Program(len(code), filters)
    require(lib.syscall(seccomp, 1, 1, C.byref(program)) == 0)


def mac(inputs, runtime, scratch):
    sandbox = C.CDLL("/usr/lib/libsandbox.dylib")
    read = " ".join("(literal " + json.dumps(s, ensure_ascii=False) + ")" for s in inputs)
    profile = (
        "(version 1)(deny default)(allow sysctl-read)"
        "(allow file-read* (subpath "
        + json.dumps(runtime, ensure_ascii=False)
        + ") "
        + read
        + ")(allow file-read* file-write* (subpath "
        + json.dumps(scratch, ensure_ascii=False)
        + "))"
    )
    require(sandbox.sandbox_init(profile.encode(), 0, None) == 0)


def restrict(inputs, large=False):
    scratch = os.getcwd()
    runtime = os.path.realpath(sys.prefix)
    for key, n in [
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_CPU, 600 if large else 120),
        (resource.RLIMIT_NOFILE, 128),
        (resource.RLIMIT_FSIZE, (8192 if large else 512) << 20),
    ]:
        resource.setrlimit(key, (n, n))
    if sys.platform == "linux":
        require(len(os.listdir("/proc/self/task")) == 1)
        limit = (1536 if large else 704) << 20
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        linux(inputs, runtime, scratch)
    elif sys.platform == "darwin":
        mac(inputs, runtime, scratch)
    else:
        raise RuntimeError("isolation unavailable")
    try:
        os.open("/etc/passwd", os.O_RDONLY)
    except PermissionError:
        pass
    else:
        raise RuntimeError("isolation unavailable")
    try:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
    except PermissionError:
        pass
    else:
        raise RuntimeError("network allowed")
    with open(".probe", "wb") as f:
        f.write(b"test")
    os.unlink(".probe")
