# SPDX-License-Identifier: Apache-2.0
"""Minimal independent test writer for flat INT32 and UTF-8 pages."""

import gzip
import struct
import zlib


def varint(n):
    data = bytearray()
    while n >= 128:
        data.append(n % 128 + 128)
        n //= 128
    data.append(n)
    return bytes(data)


def positive(n):
    assert n >= 0
    return varint(n * 2)


def integer(n):
    return positive(n) if n >= 0 else varint(-2 * n - 1)


def blob(data):
    return varint(len(data)) + data


def group(*fields):
    data = bytearray()
    last = 0
    for k, typ, value in fields:
        assert 1 <= k - last <= 15
        data.append((k - last) * 16 + typ)
        data.extend(value)
        last = k
    data.append(0)
    return bytes(data)


def checksummed(page, corrupt):
    value = zlib.crc32(page) ^ int(corrupt)
    return integer(value if value < 2**31 else value - 2**32)


def fixture(
    *,
    v2=False,
    compressed=False,
    corrupt=False,
    payload=8,
    adjust=0,
    external=False,
    encrypted=False,
    dictionary=False,
    extra=0,
    dictionary_entries=1,
    nulls=0,
    def_bytes=0,
    signedness=17,
    offset=0,
    broken=False,
    text_bytes=None,
):
    root = group((4, 8, blob(b"table")), (5, 5, positive(1)))
    storage, count = 1, 2
    if text_bytes is not None:
        storage, count, signedness, payload = 6, 32, 0, text_bytes
    column = group(
        (1, 5, positive(storage)), (3, 5, positive(0)), (4, 8, blob(b"x")), (6, 5, positive(signedness))
    )
    body = struct.pack("<ii", -2, 4)
    if text_bytes is not None:

        def value(n):
            return struct.pack("<I", n - 4) + b"x" * (n - 4)

        size, remainder = divmod(text_bytes, count)
        body = value(size) * (count - 1) + value(size + remainder)
    codec = 2 if compressed else 0
    content = gzip.compress(body, mtime=0) if compressed else body
    if broken:
        content = content[:-1]
    if v2:
        header = group(
            (1, 5, positive(count)),
            (2, 5, positive(nulls)),
            (3, 5, positive(count)),
            (4, 5, positive(0)),
            (5, 5, positive(def_bytes)),
            (6, 5, positive(0)),
            (7, 1 if compressed else 2, b""),
        )
    else:
        header = group(
            (1, 5, positive(count)), (2, 5, positive(0)), (3, 5, positive(3)), (4, 5, positive(3))
        )
    page = group(
        (1, 5, positive(3 if v2 else 0)),
        (2, 5, positive(payload)),
        (3, 5, positive(len(content))),
        (4, 5, checksummed(content, corrupt)),
        (8 if v2 else 5, 12, header),
    )
    prefix = b""
    if dictionary:
        dictionary_body = struct.pack("<i", 1)
        spec = group((1, 5, positive(dictionary_entries)), (2, 5, positive(0)))
        dictionary_page = group(
            (1, 5, positive(2)), (2, 5, positive(4)), (3, 5, positive(4)), (7, 12, spec)
        )
        prefix = (dictionary_page + dictionary_body) * (extra + 1)
    data = prefix + page + content
    decoded = len(prefix) + len(page) + payload + adjust
    meta = group(
        (1, 5, positive(storage)),
        (2, 9, b"\x25" + positive(0) + positive(3)),
        (3, 9, b"\x18" + blob(b"x")),
        (4, 5, positive(codec)),
        (5, 6, positive(count)),
        (6, 6, positive(decoded)),
        (7, 6, positive(len(data))),
        (9, 6, positive(4 + len(prefix) + offset)),
        *([(11, 6, positive(4))] if dictionary else []),
    )
    chunk = group(
        *([(1, 8, blob(b"other-column"))] if external else []),
        (2, 6, positive(4)),
        (3, 12, meta),
    )
    rows = group((1, 9, b"\x1c" + chunk), (2, 6, positive(decoded)), (3, 6, positive(count)))
    footer = group(
        (1, 5, positive(1)),
        (2, 9, b"\x2c" + root + column),
        (3, 6, positive(count)),
        (4, 9, b"\x1c" + rows),
        *([(8, 12, b"\0")] if encrypted else []),
    )
    return b"PAR1" + data + footer + struct.pack("<I", len(footer)) + b"PAR1"
