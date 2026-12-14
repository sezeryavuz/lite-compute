"""Known counts for each edge of a local table, including unobserved cells."""

# SPDX-License-Identifier: Apache-2.0
import math

from domain import close, col, independent, method_id, source

groups = [f"G{i:02d}" for i in range(100)]
outcomes = [f"V{i:02d}" for i in range(97)] + ["__proto__", "<i>end</i>", "<i>end</i> "]
variables = [f"measurement_{i:03d}" for i in range(200)]


def counts(c):
    fields = [
        col("group", "category", levels=groups, reference=groups[0], nulls=[""]),
        col("outcome", "category", levels=outcomes, reference=outcomes[0], nulls=[""]),
    ]
    # Six resolved outcomes. Three further rows are only partly identified.
    sample = [("G00", "V00")] * 2 + [("G99", "V00")] + [("G99", outcomes[-1])] * 3
    sample += [("", ""), ("G35", ""), ("", "V90")]
    v = source(c, sample, fields, "Declared levels")
    run = c.fit(
        v,
        dict(method=method_id("frequency"), group="group", response="outcome", missing="available_cases"),
    )
    e = run["result"]["estimates"]
    assert run["result"]["counts"] == dict(total=9, selected=9, used=6)
    assert e["eligible"] == 6 and e["unknown"] == 3 and len(e["cells"]) == 10000
    for i, cell in enumerate(e["cells"]):
        g, k = divmod(i, 100)
        assert (cell["group"], cell["level"]) == (groups[g], outcomes[k])
        n = {(0, 0): 2, (99, 0): 1, (99, 99): 3}.get((g, k), 0)
        row = {0: 2, 99: 4}.get(g, 0)
        column = 3 if k in (0, 99) else 0
        assert cell["n"] == n and cell["total"] == n / 6
        assert cell["row"] == (n / row if row else None)
        assert cell["column"] == (n / column if column else None)
    return run


def one_way(c):
    rows = [(f"sample{i:04d}",) for i in range(10000)]
    v = source(c, rows, [col("id", "id")], "Sample labels")
    run = c.fit(v, dict(method=method_id("frequency"), response="id"))
    e = run["result"]["estimates"]
    assert len(e["cells"]) == 10000
    for i, cell in enumerate(e["cells"]):
        assert cell == dict(group="all", level=rows[i][0], n=1, row=1 / 10000, column=1, total=1 / 10000)
    return run


def patterns(c):
    # All 10-bit patterns in numeric order. Repeating each bit 20 times
    # forces compact pattern representation. Repeat a retained mask and
    # one that was over the cap. The latter has no declared group.
    masks = [*range(1024), 0, 1002]
    rows = [
        (
            i // 2,
            "" if i == 1025 else groups[i % 71],
            *["" if k & (1 << (j % 10)) else "ok" for j in range(len(variables))],
        )
        for i, k in enumerate(masks)
    ]
    fields = [col("id", "id"), col("group", "text", nulls=[""])]
    fields.extend(col(v, "text", nulls=[""]) for v in variables)
    data = source(c, rows, fields, "Wide patterns")
    recipe = dict(
        method=method_id("profile"),
        columns=variables,
        group="group",
        design=dict(kind="unknown", unitKey="id"),
    )
    run = c.fit(data, recipe)
    e = run["result"]["estimates"]
    assert (e["records"], e["complete"], e["distinctUnits"], e["duplicates"]) == (1026, 2, 513, 513)
    assert len(e["patterns"]) == 1000 and e["overflow"] == 25
    for i, p in enumerate(e["patterns"]):
        assert p == dict(mask=(f"{i:010b}"[::-1]) * 20, n=2 if not i else 1)
    assert len(e["byGroup"]) == 71 and e["unknownGroup"]["records"] == 1
    for j, name in enumerate(variables):
        assert e["missing"][name] == 512 + int(bool(1002 & (1 << (j % 10))))
    last = e["byGroup"]["G70"]
    assert (last["records"], last["complete"], last["distinctUnits"], last["duplicates"]) == (
        14,
        0,
        14,
        0,
    )
    assert last["missing"][variables[-1]] == 7 and e["unknownGroup"]["missing"][variables[-1]] == 1
    return run


def independence(c):
    # Row and column margins are 100. Move one observation in each
    # row from its cyclic successor to the diagonal. All expectations
    # remain 10 and the twenty nonzero deviations have magnitude one.
    rows = []
    for i in range(10):
        for j in range(10):
            n = 10 + int(i == j) - int((i + 1) % 10 == j)
            for _ in range(n):
                rows.append((len(rows), groups[i], outcomes[j]))
    v = source(c, rows, [col("id", "id"), col("arm", "text"), col("outcome", "text")], "Balanced margins")
    run = c.fit(
        v, dict(method=method_id("chi_square"), group="arm", response="outcome", design=independent)
    )
    e = run["result"]["estimates"]
    assert e["df"] == 81 and e["rows"] == groups[:10] and e["columns"] == outcomes[:10]
    close(e["statistic"], 2)
    close(e["cramerV"], math.sqrt(2 / 9000))
    for i in range(10):
        for j in range(10):
            d = int(i == j) - int((i + 1) % 10 == j)
            assert e["expected"][i][j] == 10 and e["table"][i][j] == 10 + d
            close(e["pearsonResiduals"][i][j], d / math.sqrt(10))
            close(e["standardized"][i][j], d / math.sqrt(8.1))
    return run
