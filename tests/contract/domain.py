# SPDX-License-Identifier: Apache-2.0
"""Independent numerical comparisons. No application packages."""

import json
import math
import os
from pathlib import Path

from client import lab, rights, sha
from formats import assay_schema, col
from transform import assay, clean

here = Path(__file__).resolve().parents[1] / "science"
references = {
    s[0]: list(map(float, s[1:]))
    for line in (here / "reference.tsv").read_text().splitlines()
    if (s := line.split())
}
strd = json.loads((here / "strd.json").read_text())
independent = dict(kind="independent", unitKey="id", allocation="specimen", independent=True)


def close(got, want, absolute=None):
    if isinstance(want, (list, tuple)):
        for actual, ref in zip(got, want, strict=True):
            close(actual, ref, absolute)
        return
    assert math.isfinite(got)
    if absolute is None:
        absolute = 1e-12 + 1e-10 * abs(want)
    assert abs(got - want) <= absolute, (got, want, absolute)


def refdata(name):
    b = (Path(os.environ["LC_STRD"]) / (name + ".dat")).read_bytes()
    assert sha(b) == strd[name]["sha256"]
    return [line.split() for line in b.decode("ascii").splitlines()[60:] if line.strip()]


def source(c, rows, cols, title="Synthetic data", grant=rights):
    b = ",".join(col["name"] for col in cols) + "\n"
    b += "".join(",".join(map(str, row)) + "\n" for row in rows)
    return c.upload(c.dataset(title, grant), b.encode(), dict(format="csv", columns=cols))


def method_id(k):
    if k == "distribution":
        return k + "@1.0.5"
    if k in ("pearson", "linear", "hc3"):
        return k + "@1.0.4"
    if k in ("anova", "welch_anova", "one"):
        return k + "@1.0.3"
    if k in ("describe", "covariance", "paired", "welch", "student", "yuen"):
        return k + "@1.0.2"
    if k in (
        "bh",
        "profile",
        "dot",
        "mann_whitney",
        "signed_rank",
        "kruskal",
        "spearman",
        "fisher",
    ):
        return k + "@1.0.1"
    return k + "@1.0.0"


def fit(c, v, k, **args):
    return c.fit(
        v,
        dict(
            method=method_id(k),
            floatReview=True,
            **args,
        ),
    )["result"]["estimates"]


def preview_error(c, v, k, code, **args):
    err = c.post(
        "/versions/" + v["id"] + "/preview",
        dict(
            method=method_id(k),
            floatReview=True,
            **args,
        ),
        expected=422,
    )
    assert err["error"]["code"] == code, err


def descriptive(c):
    v = c.upload(c.dataset("Assay"), assay, assay_schema())
    args = dict(response="level", group="arm", where=[dict(column="role", op="eq", value="specimen")])
    preview_error(c, v, "describe", "UNIT", **args)
    w = c.transform(v, clean)
    preview_error(c, w, "describe", "MISSING_REQUIRED", **args)
    r = c.fit(w, dict(method="describe@1.0.2", floatReview=True, missing="available_cases", **args))[
        "result"
    ]
    assert r["counts"] == dict(total=10, selected=9, used=7)
    assert r["exclusions"]["missing"] == [4, 9] and r["exclusions"]["outside"] == [10]
    groups = r["estimates"]["groups"]
    for label, mean, var in (("A", 11, 1), ("B", 13, 2)):
        assert groups[label]["mean"] == mean and groups[label]["variance"] == var
    assert (
        fit(c, w, "profile", columns=["sample", "level"], design=dict(kind="unknown", unitKey="sample"))[
            "distinctUnits"
        ]
        == 10
    )
    assert fit(c, w, "frequency", response="role", group="arm")["eligible"] == 10
    assert (
        fit(c, w, "moments", response="level", missing="available_cases")["groups"]["all"]["mean"]
        == 21.875
    )
    x = source(
        c,
        [(i, y) for i, y in enumerate((5, 4, 4, 6, 8, 9), 1)],
        [col("x", "int64", unit="1"), col("y", "int64", unit="m")],
    )
    g = fit(c, x, "describe", response="y")["groups"]["all"]
    close(
        [g[k] for k in ("mean", "variance", "sd", "min", "q1", "median", "q3", "max", "mad")],
        references["summary"],
    )
    close(fit(c, x, "dot", x="x", y="y")["value"], 143)
    close(fit(c, x, "norm", x="x")["value"], math.sqrt(91))
    b = source(
        c, [(i, "yes" if i < 3 else "no") for i in range(8)], [col("id", "id"), col("event", "text")]
    )
    close(
        fit(c, b, "wilson", response="event", event="yes", design=independent)["interval"],
        references["wilson"],
    )
    if os.getenv("LC_STRD"):
        y = refdata("NumAcc4")
        assert len(y) == 1001
        z = source(c, y, [col("y", "decimal", scale=1, unit="1")], "NumAcc4", nist_rights("NumAcc4"))
        for k in ("moments", "describe"):
            est = fit(c, z, k, response="y")["groups"]["all"]
            for name, tol in zip(("mean", "sd"), strd["NumAcc4"]["abs"]):
                close(est[name], strd["NumAcc4"][name], tol)
        print("NumAcc4 two-pass reference check", est["mean"], est["sd"])
    print("C1 C2 M0 independent vectors passed")


def nist_rights(name):
    return dict(
        rights,
        creator="NIST",
        license="NIST data terms, local verification only",
        source="NIST StRD",
        citation="https://www.itl.nist.gov/div898/strd/" + strd[name]["path"],
        basis="Numerical verification",
        version=strd[name]["sha256"],
        originals=False,
        rows=False,
        metadata=False,
        results=False,
    )


if __name__ == "__main__":
    with lab() as c:
        descriptive(c)
