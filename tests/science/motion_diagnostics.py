"""Exact expectations for the five measured pairs, including both leverage endpoints."""

# SPDX-License-Identifier: Apache-2.0
import json
from fractions import Fraction as Q
from hashlib import sha256


def ratio(x):
    return str(x.numerator) + "/" + str(x.denominator)


def diagnostics(change):
    # The design is fixed. Adding one metre at time 4 shifts the fit by
    # its column of the projection matrix, H[i,4]=1/5+(i-2)(4-2)/10.
    assert change in (0, 1)
    rows = []
    for t in range(5):
        fitted = 2 * t + change * Q(t - 1, 5)
        d = 2 * t + int(t == 4) * change
        leverage = Q(2 + (t - 2) ** 2, 10)
        rows.append(
            dict(
                record=t + 1,
                x=ratio(t),
                y=ratio(d),
                fitted=ratio(fitted),
                residual=ratio(d - fitted),
                leverage=ratio(leverage),
                influential=False,
            )
        )
    assert sum(Q(r["leverage"]) for r in rows) == 2
    assert max(Q(r["leverage"]) for r in rows) < Q(4, 5)
    encoded = "".join(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n" for r in rows)
    return rows, sha256(encoded.encode("ascii")).hexdigest()


if __name__ == "__main__":
    for i in (0, 1):
        print(i, diagnostics(i)[1])
