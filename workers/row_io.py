# SPDX-License-Identifier: Apache-2.0
"""Line-oriented scratch streams. Use the same bytes as common.canonical."""

import json

# A job has one writer per stage. Reuse the encoder without retaining rows.
BUFFER = 128 * 1024
_encode = json.JSONEncoder(
    separators=(",", ":"), sort_keys=True, allow_nan=False, ensure_ascii=False
).encode


def line(value):
    return _encode(value).encode("utf-8") + b"\n"


def matrix():
    # This file was produced by the projection stage as UTF-8. Avoid
    # guessing an encoding for each observation, including a BOM lookup.
    with open("matrix", encoding="utf-8", newline="\n", buffering=BUFFER) as f:
        decode = json.JSONDecoder().decode
        for entry in f:
            yield decode(entry)
