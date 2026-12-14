"""Independent rational targets for complete and partially observed sums."""

# SPDX-License-Identifier: Apache-2.0
from fractions import Fraction

from motion import raw, recipe, schema

test = dict(method="summary@1.0.0", y="c2", missing="available_cases")
study = "Distances on a fixed selection"
large = "One millionth in a thousand readings"
origin = 999_999_999
eps = Fraction(1, 10**6)
increment = eps / 1000


def ratio(x):
    return f"{x.numerator}/{x.denominator}"


def check(run, counts, unit, bounds, total):
    size, selected, n = counts
    assert run["result"]["counts"] == dict(total=size, selected=selected, used=n)
    assert run["result"]["estimates"] == dict(
        n=n,
        missing=selected - n,
        unit=unit,
        min=ratio(bounds[0]),
        max=ratio(bounds[1]),
        sum=ratio(total),
        mean=ratio(Fraction(total, n)),
    )


def motion(c):
    d = c.dataset(study)
    versions = []
    for content in (raw, raw.replace(b"4,8", b"4,9"), raw.replace(b"6,30", b"6,31")):
        versions.append(c.upload(d, content, schema, parent=versions[-1]["id"] if versions else ""))
    where = recipe["where"]
    saved = [c.fit(v, dict(test, where=where)) for v in versions]
    for run, extra in zip(saved, [0, 1, 0], strict=True):
        check(run, (7, 6, 5), "m", (0, 8 + extra), 20 + extra)
    all_rows = c.fit(versions[0], test)
    check(all_rows, (7, 7, 6), "m", (0, 30), 50)
    subset = c.fit(versions[0], dict(test, where=[dict(where[0], bounds=["1", "4"])]))
    check(subset, (7, 4, 4), "m", (2, 8), 20)
    units = dict(schema, columns=[schema["columns"][0], dict(schema["columns"][1], unit="cm")])
    revision = c.upload(d, raw, units, parent=versions[-1]["id"])
    other = c.fit(revision, dict(test, where=where))
    check(other, (7, 6, 5), "cm", (0, 8), 20)
    return saved, all_rows, subset, other


def tiny(c):
    d = c.dataset(large)
    prefix = "time,distance\n" + "".join(f"{i},{origin}\n" for i in range(999))
    runs = []
    parent = ""
    for i, suffix in enumerate(("000000", "000001")):
        content = (prefix + f"999,{origin}.{suffix}\n").encode()
        version = c.upload(d, content, schema, parent=parent)
        parent = version["id"]
        runs.append(c.fit(version, test))
        check(runs[-1], (1000, 1000, 1000), "m", (origin, origin + i * eps), 1000 * origin + i * eps)
    # The mean changes by exactly one billionth, much smaller than
    # half a binary64 spacing at this origin. Neither double can tell.
    assert float(origin) == float(origin + increment) and increment > 0
    return runs
