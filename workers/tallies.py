# SPDX-License-Identifier: Apache-2.0
"""Bounded count summaries. No row matrix or unbounded Python set of unit keys."""

from collections import Counter, defaultdict

from common import MIB, canonical, need, unit


def level_text(value):
    if type(value) is bool:
        return "true" if value else "false"
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def declared(cols, key):
    if key is None:
        return []
    c = cols[key]
    if c["type"] == "bool":
        return ["false", "true"]
    return c.get("levels", [])


def unknown_unit(ident, column):
    unknown = ident + " IS NULL"
    if column["type"] in ("text", "id", "category", "ordered"):
        # Match Python's whitespace-only test without trimming or
        # normalizing any nonblank ID. The column is positional and
        # the bounded pattern is constant, independent of the data.
        unknown += " OR regexp_full_match(" + ident + r", '[\x09-\x0d\x1c-\x20\x{85}\p{Z}]*')"
    return unknown


class Profile:
    def __init__(self, r, cols, ids):
        self.group = r.get("group")
        self.key = r.get("design", {}).get("unitKey")
        if self.key:
            self.key_column = cols[self.key]
            need(
                unit(self.key_column) != "mixed",
                "UNIT_KEY",
                "Choose a key with consistent units.",
                column=self.key,
            )
        self.columns = r["columns"]
        self.indices = [ids.index(i) for i in self.columns]
        self.declared = declared(cols, self.group)
        self.patterns = Counter()
        self.missing = Counter()
        self.per_group = defaultdict(Counter)
        self.complete = self.overflow = 0
        self.group_complete = Counter()

    def add(self, g, values):
        pattern = tuple(j for j, pos in enumerate(self.indices) if values[pos] is None)
        if self.group:
            missing = self.per_group[g]
            need(
                len(self.per_group) * len(self.columns) <= 100000,
                "PROFILE_SIZE",
                "Choose fewer group and column combinations.",
            )
        if not pattern:
            self.complete += 1
            self.group_complete[g] += 1
        for j in pattern:
            self.missing[j] += 1
            if self.group:
                missing[j] += 1
        if len(self.patterns) < 1000 or pattern in self.patterns:
            self.patterns[pattern] += 1
        else:
            self.overflow += 1

    def finish(self, db, selection, params, names, used, counts):
        # Count distinct keys in the spillable engine. Units represented in
        # several groups count once in the total and once within each group.
        def keys(grouped):
            field = names[self.key]
            f = "CASE WHEN " + unknown_unit(field, self.key_column) + " THEN NULL ELSE " + field + " END"
            g = names[self.group] if grouped else "NULL"
            sql = (
                "SELECT "
                + g
                + ",count("
                + f
                + "),count(DISTINCT "
                + f
                + ")"
                + selection
                + (" GROUP BY " + g if grouped else "")
            )
            return {
                level_text(k): (known, unique) for k, known, unique in db.execute(sql, params).fetchall()
            }

        def stats(n, complete, missing, known):
            identified, unique = known
            return dict(
                records=n,
                complete=complete,
                distinctUnits=unique if self.key else None,
                duplicates=identified - unique if self.key else None,
                unknownUnitKeys=n - identified if self.key else None,
                missing={name: missing[j] for j, name in enumerate(self.columns)},
            )

        total = keys(False)[None] if self.key else (0, 0)
        result = stats(used, self.complete, self.missing, total)
        if self.group:
            groups = list(dict.fromkeys([*self.declared, *self.per_group]))
            need(
                len(groups) * len(self.columns) <= 100000,
                "PROFILE_SIZE",
                "Choose fewer group and column combinations.",
            )
            per_key = keys(True) if self.key else {}
            result["byGroup"] = {}
            for g in groups:
                summary = stats(
                    counts.get(g, {}).get("selected", 0),
                    self.group_complete[g],
                    self.per_group[g],
                    per_key.get(g, (0, 0)),
                )
                if g is None:
                    result["unknownGroup"] = summary
                else:
                    result["byGroup"][g] = summary
        size = sum(sum(len(self.columns[j]) + 3 for j in pattern) for pattern in self.patterns)
        if size <= MIB:
            rows = [
                dict(columns=[self.columns[j] for j in pattern], n=n)
                for pattern, n in self.patterns.items()
            ]
        else:
            # Bit order follows the frozen recipe. A one means missing.
            rows = []
            for pattern, n in self.patterns.items():
                bits = ["0"] * len(self.columns)
                for j in pattern:
                    bits[j] = "1"
                rows.append(dict(mask="".join(bits), n=n))
        result.update(patterns=rows, overflow=self.overflow)
        need(len(canonical(result)) < 3 * MIB, "PROFILE_SIZE", "Choose fewer groups or columns.")
        return result


class Frequencies:
    def __init__(self, k, r, cols, ids):
        self.kind = k
        self.group = r.get("group")
        self.index = ids.index(r["response"])
        self.max_levels = 100 if self.group else 10000
        self.groups = declared(cols, self.group)
        self.levels = declared(cols, r["response"])
        self.rows = Counter(dict.fromkeys(self.groups, 0) if self.group else {"all": 0})
        self.cols = Counter(dict.fromkeys(self.levels, 0))
        self.cells = Counter()
        self.size = 0
        self.check()

    def check(self):
        need(
            len(self.rows) <= 100 and len(self.cols) <= self.max_levels,
            "CATEGORY_LIMIT",
            "Use up to 100 rows and columns in a cross-tabulation or 10,000 categories in a one-way table.",
        )

    def observe(self, g, values):
        outcome = level_text(values[self.index])
        if g is not None and g not in self.rows:
            self.size += len(g.encode())
            self.rows[g] = 0
        if outcome is not None and outcome not in self.cols:
            self.size += len(outcome.encode())
            self.cols[outcome] = 0
        need(self.size < MIB, "LABEL_SIZE", "Use shorter labels or fewer categories.")
        self.check()

    def add(self, g, values):
        outcome = level_text(values[self.index])
        self.rows[g] += 1
        self.cols[outcome] += 1
        self.cells[g, outcome] += 1
        self.check()

    def finish(self, r):
        groups = self.groups or sorted(self.rows)
        levels = self.levels or sorted(self.cols)
        if self.kind == "wilson":
            need(
                len(levels) <= 2 and r["event"] in levels,
                "EVENT",
                "Choose one event from a binary response with a reviewed dictionary.",
            )
        elif self.kind != "frequency":
            need(
                min(len(groups), len(levels)) >= 2
                and min(self.rows.values())
                and min(self.cols.values()),
                "MARGINS",
                "Every declared group and response level must have an observed count.",
            )
            if self.kind == "chi_square":
                need(
                    min(self.rows.values()) * min(self.cols.values()) >= 5 * sum(self.rows.values()),
                    "EXPECTED_COUNTS",
                    "Each expected cell must reach five. Inspect the frequency table.",
                )
            if self.kind == "fisher":
                need(len(groups) == len(levels) == 2 and r["event"] in levels, "TABLE_SHAPE")
        # Labels repeat in cells. Bound their *expanded* size too.
        size = len(groups) * len(canonical(levels)) + len(levels) * len(canonical(groups))
        need(size < 2 * MIB, "LABEL_SIZE", "Use shorter labels or fewer categories.")
        return dict(
            groups=groups, levels=levels, counts=[[self.cells[g, y] for y in levels] for g in groups]
        )
