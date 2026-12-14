"""Hand margins and odds for a corrected response, exclusions and renamed labels."""

# SPDX-License-Identifier: Apache-2.0
import math

from domain import close, col, independent, method_id
from summary_examples import pair

correction = "One corrected binary response"
arms = [f"G{i:02d}" for i in range(17)] + ["__proto__", "<i>last</i>", "<i>last</i> "]
renamed = "Outcome reference"
fewer = "Incomplete visits"
replacement = "Response dictionary"


def odds(c):
    # Two successes in five units with fixed margins. Conditional
    # probabilities are proportional to 3, 6*theta and theta**2.
    # At one success, E(X)=1 gives theta**2=3. At zero, theta=0.
    dataset = c.dataset(renamed)
    schema = dict(format="csv", columns=[col("id", "id"), col("arm", "text"), col("flag", "text")])
    request = dict(
        method=method_id("fisher"),
        response="flag",
        event="yes",
        group="arm",
        contrast=["A", "B"],
        design=independent,
        fixedMargins=True,
    )
    parent = ""
    saved = []
    for i, other in enumerate(["no", "no", "deferred"]):
        events = {2, 3} if i == 0 else {0, 3}
        raw = "id,arm,flag\n" + "".join(
            f"{j},{'A' if j < 2 else 'B'},{'yes' if j in events else other}\n" for j in range(5)
        )
        version = c.upload(dataset, raw.encode(), schema, parent=parent)
        parent = version["id"]
        run = c.fit(version, request)
        e = run["result"]["estimates"]
        assert e["rows"] == ["A", "B"] and e["columns"] == ["yes", other] and e["reference"] == other
        assert e["table"] == ([[0, 2], [2, 1]] if i == 0 else [[1, 1], [1, 2]])
        close([e["p"], e["estimate"]], [4 / 10, 0] if i == 0 else [1, math.sqrt(3)])
        saved.append(run)
    return saved


def corrected(c):
    fields = [
        col("id", "id"),
        col("arm", "category", levels=arms, reference=arms[0]),
        col("flag", "category", levels=["yes", "no"], reference="no"),
    ]

    def sample(switch):
        return [
            (12 * i + j, arm, "yes" if j < 7 - int(switch and i == 19) else "no")
            for i, arm in enumerate(arms)
            for j in range(12)
        ]

    versions = pair(c, correction, fields, sample(False), sample(True))
    known = dict(kind="unknown", unitKey="id")
    frequencies = []
    chi = []
    intervals = []
    for changed, v in enumerate(versions):
        y = 140 - changed
        n = 240 - y
        f = c.fit(v, dict(method=method_id("frequency"), response="flag", group="arm", design=known))
        q = c.fit(
            v, dict(method=method_id("chi_square"), response="flag", group="arm", design=independent)
        )
        w = c.fit(v, dict(method=method_id("wilson"), response="flag", event="yes", design=independent))
        e = f["result"]["estimates"]
        assert e["eligible"] == 240 and e["unknown"] == 0
        assert e["columnMargins"] == {"yes": y, "no": n} and e["rowMargins"] == dict.fromkeys(arms, 12)
        t = q["result"]["estimates"]
        # Each arm has 12 observations. Deviations after the correction
        # are 1/20 in 19 arms and -19/20 in one, with opposite signs
        # for the other label. The Pearson sum is 19*(1/y + 1/n).
        statistic = 19 * (1 / y + 1 / n) if changed else 0
        assert t["df"] == 19 and t["rows"] == arms and t["columns"] == ["yes", "no"]
        close([t["statistic"], t["cramerV"]], [statistic, math.sqrt(statistic / 240)])
        for i, arm in enumerate(arms):
            found = 7 - int(changed and i == 19)
            for k, (count, margin) in enumerate([(found, y), (12 - found, n)]):
                cell = e["cells"][i * 2 + k]
                assert (cell["group"], cell["n"]) == (arm, count)
                close(
                    [cell["row"], cell["column"], cell["total"]],
                    [count / 12, count / margin, count / 240],
                )
                expected = margin / 20
                residual = (count - expected) / math.sqrt(expected)
                close(
                    [t["expected"][i][k], t["pearsonResiduals"][i][k], t["standardized"][i][k]],
                    [expected, residual, residual / math.sqrt((19 / 20) * (1 - margin / 240))],
                )
        assert w["result"]["estimates"]["events"] == y
        frequencies.append(f)
        chi.append(q)
        intervals.append(w)
    opposite = c.fit(
        versions[1], dict(method=method_id("wilson"), response="flag", event="no", design=independent)
    )
    return frequencies, chi, intervals, opposite


def unknown(c):
    fields = [
        col("id", "id", nulls=[""]),
        col("arm", "text", nulls=[""]),
        col("flag", "text", nulls=[""]),
    ]
    a = [("01", "L", "yes"), ("01", "L", "no"), ("02", "R", "no"), ("03", "R", "yes"), ("", "", "no")]
    b = [*a[:3], ("03", "R", ""), a[4]]
    versions = pair(c, fewer, fields, a, b)
    profiles = []
    tables = []
    known = dict(kind="unknown", unitKey="id")
    for changed, version in enumerate(versions):
        p = c.fit(
            version,
            dict(method=method_id("profile"), columns=["id", "arm", "flag"], group="arm", design=known),
        )
        e = p["result"]["estimates"]
        assert e["missing"] == dict(id=1, arm=1, flag=changed)
        assert (e["complete"], e["distinctUnits"], e["duplicates"], e["unknownUnitKeys"]) == (
            4 - changed,
            3,
            1,
            1,
        )
        f = c.fit(
            version,
            dict(
                method=method_id("frequency"),
                response="flag",
                group="arm",
                design=known,
                missing="available_cases",
            ),
        )
        e = f["result"]["estimates"]
        assert (e["eligible"], e["unknown"]) == (4 - changed, 1 + changed)
        assert e["rowMargins"] == {"L": 2, "R": 2 - changed}
        profiles.append(p)
        tables.append(f)
    subset = c.fit(
        versions[1],
        dict(tables[-1]["recipe"], where=[dict(column="arm", op="eq", value="L")], exploratory=True),
    )
    assert subset["result"]["counts"] == dict(total=5, selected=2, used=2)
    return profiles, tables, subset


def labels(c):
    fields = [col("code", "text")]
    versions = pair(c, replacement, fields, [("X",), ("Y",), ("Z",)], [("X",), ("Y",), ("Z ",)])
    pair_of_runs = [
        c.fit(version, dict(method=method_id("frequency"), response="code")) for version in versions
    ]
    for k, r in enumerate(pair_of_runs):
        e = r["result"]["estimates"]
        assert e["rowMargins"] == {"all": 3} and e["columnMargins"] == {
            "X": 1,
            "Y": 1,
            "Z" + (" " * k): 1,
        }
    return pair_of_runs
