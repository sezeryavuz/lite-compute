"""One visit changed and two records moved. Row positions are one based."""

# SPDX-License-Identifier: Apache-2.0
from contrast_changes import columns, recipe, visits
from domain import close
from summary_examples import pair

title = "Reordered visits"
labels = ["A", "y:A"]
# A colon join would give x:y:A for both row 1 and row 4. Numeric
# conversion would merge 03 and 3. Keep each typed component intact.
earlier = [
    ("x:y", "A", 2),
    ("x:y", "y:A", 1),
    ("x", "A", 3),
    ("x", "y:A", 1),
    ("03", "A", 4),
    ("03", "y:A", 1),
    ("3", "A", 5),
    ("3", "y:A", 1),
]
later = [("3", "A", 1), *earlier[1:6], earlier[0], earlier[7]]
choices = recipe("paired", visits, contrast=labels)
ranked = recipe("signed_rank", visits, contrast=labels, precision=0, symmetry=True)
# Reference row, current row, operation, field, old and new typed values.
positional = [
    (1, 1, "value", "id", "x:y", "3"),
    (1, 1, "value", "y", "2", "1"),
    (7, 7, "value", "id", "3", "x:y"),
    (7, 7, "value", "y", "5", "2"),
]
matched = [
    (1, 7, "moved", "ordinal", 1, 7),
    (7, 1, "moved", "ordinal", 7, 1),
    (7, 1, "value", "y", "5", "1"),
]
reversed_match = [
    (1, 7, "moved", "ordinal", 1, 7),
    (1, 7, "value", "y", "1", "5"),
    (7, 1, "moved", "ordinal", 7, 1),
]


def visits_study(c):
    source = pair(c, title, columns, earlier, later)
    means = [c.fit(v, choices) for v in source]
    for run, delta in zip(means, [(1 + 2 + 3 + 4) / 4, (1 + 2 + 3 + 0) / 4], strict=True):
        e = run["result"]["estimates"]
        assert e["independentUnits"] == 4 and e["df"] == 3
        close(e["estimate"], delta)
    return source, means


def endpoint(a, b, mode=""):
    return "/runs/" + a["id"] + "/compare?with=" + b["id"] + mode


def records(report):
    assert report["changed"] == len(report["edits"]) and not report["truncated"]
    return [
        (e["record"], e["otherRecord"], e.get("operation", "value"), e["column"], e["before"], e["after"])
        for e in report["edits"]
    ]
