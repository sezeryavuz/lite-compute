# SPDX-License-Identifier: Apache-2.0
"""Numerical stage. Inputs are the bounded, ordered projection from the data worker."""

import json
import math
import warnings
from collections import Counter
from fractions import Fraction

import inference
import linear
import numpy as np
from common import Reject, digest, exact_bits, need, real, unit
from reductions import Moments, Ordered, as_number, exact_dot, inside_edge, origin
from row_io import BUFFER, line, matrix
from scipy import linalg, stats
from tallies import level_text
from units import ABSOLUTE, difference, power_unit, product


class Analysis:
    def __init__(self, q):
        with open("population.json", "rb") as f:
            header = json.load(f)
        self.r = q["recipe"]
        self.kind = self.r["method"].split("@")[0]
        self.cols = {c["id"]: c for c in q["schema"]["columns"]}
        self.ids = header["ids"]
        self.result = header["result"]
        self.report = header.get("report")
        self.design = self.r.get("design", {})
        self.warnings = self.result["warnings"]
        self.n = self.result["counts"]["used"]
        self.y = self.r.get("response")
        self.unit = unit(self.cols[self.y]) if self.y else ""
        self.group = self.r.get("group")
        self.independent = self.design.get("kind") in ("independent", "paired")

    def load(self):
        self.data = {i: [] for i in ["_id", *self.ids]}
        appenders = [values.append for values in self.data.values()]
        for row in matrix():
            for append, v in zip(appenders, row, strict=True):
                append(v)
        need(len(self.data["_id"]) == self.n, "ROW_COUNT")

    def vector(self, i):
        if self.cols[i]["type"] == "ordered":
            need(self.kind in ("spearman", "mann_whitney", "kruskal"), "LEVELS")
            lookup = {level: j for j, level in enumerate(self.cols[i]["levels"], 1)}
            v = np.fromiter((lookup[k] for k in self.data[i]), dtype=np.float64, count=self.n)
        else:
            v = np.asarray(self.data[i], dtype=np.float64)
        need(np.isfinite(v).all(), "NONFINITE")
        return v

    def point(self, row):
        if len(self.result["diagnostics"]) < 40:
            self.result["diagnostics"].append(row)
        self.out.write(line(row))

    def groups(self):
        labels = self.r.get("contrast") or sorted(set(map(level_text, self.data[self.group])))
        values = self.vector(self.y)
        g = np.fromiter(map(level_text, self.data[self.group]), dtype=object, count=self.n)
        return labels, [values[g == label] for label in labels]

    def execute(self):
        k = self.kind
        with open("detail", "wb", buffering=BUFFER) as self.out:
            if k == "profile":
                return self.report
            if k in ("frequency", "wilson", "chi_square", "fisher"):
                return self.frequency()
            if k == "moments":
                return self.moments()
            self.load()
            if k == "describe":
                return self.describe()
            if k in ("linear", "hc3"):
                return linear.fit(self)
            if k in ("pearson", "spearman", "covariance"):
                return inference.association(self)
            if k in ("one", "paired", "welch", "student", "yuen", "mann_whitney", "signed_rank"):
                return inference.independent_means(self)
            if k in ("kruskal", "anova", "welch_anova", "tukey", "games_howell"):
                return inference.omnibus(self)
            if k in ("holm", "bh"):
                return inference.adjust(self)
            if k == "distribution":
                return inference.distribution(self)
            if k in ("dot", "norm"):
                x = self.vector(self.r["x"])
                u = unit(self.cols[self.r["x"]])
                if k == "dot":
                    y = self.vector(self.r["y"])
                    return dict(
                        value=exact_dot(x, y),
                        unit=product(u, unit(self.cols[self.r["y"]])),
                        alignment="same row",
                    )
                return dict(value=real(linalg.norm(x)), unit=u)
            raise Reject("METHOD", "The method is not installed.")

    def frequency(self):
        groups, levels = self.report["groups"], self.report["levels"]
        rows, cols, cells = Counter(), Counter(), Counter()
        for g, row in zip(groups, self.report["counts"], strict=True):
            rows[g] = sum(row)
            for y, count in zip(levels, row, strict=True):
                cols[y] += count
                cells[g, y] = count
        for y in levels:
            cols.setdefault(y, 0)
        if self.kind == "wilson":
            count = cols[self.r["event"]]
            n = self.n
            z = stats.norm.ppf(0.975)
            p = count / n
            center = (p + z * z / (2 * n)) / (1 + z * z / n)
            radius = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
            return dict(
                estimate=p,
                events=count,
                denominator=n,
                interval=[
                    0.0 if not count else max(0.0, center - radius),
                    1.0 if count == n else min(1.0, center + radius),
                ],
                intervalType="Wilson score, 95%",
                unit="1",
            )
        out = dict(
            rowMargins=rows,
            columnMargins=cols,
            eligible=self.n,
            unknown=self.result["counts"]["selected"] - self.n,
        )
        if self.kind == "frequency":
            out["cells"] = [
                dict(
                    group=g,
                    level=y,
                    n=cells[g, y],
                    row=cells[g, y] / rows[g] if rows[g] else None,
                    column=cells[g, y] / cols[y] if cols[y] else None,
                    total=cells[g, y] / self.n if self.n else None,
                )
                for g in groups
                for y in levels
            ]
            return out
        return inference.categorical(self, cells, groups, levels, out)

    def moments(self):
        ddof = self.r.get("ddof", 1)
        need(type(ddof) is int and ddof in (0, 1))
        groups = {}
        index = self.ids.index(self.y) + 1
        group = self.ids.index(self.group) + 1 if self.group else 0
        for row in matrix():
            g = level_text(row[group]) if group else "all"
            if g not in groups:
                groups[g] = Moments()
            groups[g].add(row[index])
        result = {}
        for g, values in groups.items():
            result[g] = dict(
                n=values.n,
                mean=values.get("mean"),
                min=values.get("min"),
                max=values.get("max"),
                variance=values.get("variance", ddof),
                sd=values.get("sd", ddof),
                sum=values.get("sum") if self.unit not in ABSOLUTE else None,
            )
        return dict(
            groups=result,
            unit=self.unit,
            spreadUnit=difference(self.unit),
            varianceUnit=power_unit(difference(self.unit), 2),
            ddof=ddof,
        )

    def describe(self):
        result = self.moments()
        probs = list(map(real, self.r.get("quantiles", [0.25, 0.5, 0.75])))
        need(0 < len(probs) <= 100 and all(0 <= p <= 1 for p in probs), "QUANTILES")
        values = self.vector(self.y)
        groups = result["groups"]
        if self.group:
            indices = {g: [] for g in groups}
            for i, label in enumerate(self.data[self.group]):
                indices[level_text(label)].append(i)
        else:
            indices = {"all": range(self.n)}
        for g, stats_g in groups.items():
            selected = indices[g]
            original = values[selected] if self.group else values
            ordered = Ordered(np.sort(original))
            q1, mid, q3 = (ordered.quantile(p) for p in (0.25, 0.5, 0.75))
            iqr = q3 - q1
            lo, hi = q1 - 3 * iqr / 2, q3 + 3 * iqr / 2
            quantiles = [ordered.quantile(p) for p in probs]
            # Binary64 observations can be compared exactly to a rational
            # boundary by rounding the lower fence up and the upper down.
            outside = (original < inside_edge(lo, True)) | (original > inside_edge(hi, False))
            datum = origin(original)
            if not datum and iqr and 8 * iqr <= abs(mid):
                # A distant endpoint need not obscure closely spaced quartiles.
                datum = as_number(mid)
            if datum:
                if "WORKING_ORIGIN" not in self.warnings:
                    self.warnings.append("WORKING_ORIGIN")
                offset = Fraction.from_float(datum)
                stats_g["relative"] = dict(
                    origin=datum,
                    median=as_number(mid - offset),
                    q1=as_number(q1 - offset),
                    q3=as_number(q3 - offset),
                    quantiles=[as_number(q - offset) for q in quantiles],
                    lowerFence=as_number(lo - offset),
                    upperFence=as_number(hi - offset),
                )
            stats_g.update(
                median=as_number(mid),
                mad=as_number(ordered.mad(mid)),
                iqr=as_number(iqr),
                q1=as_number(q1),
                q3=as_number(q3),
                probabilities=probs,
                quantiles=[as_number(q) for q in quantiles],
                lowerFence=as_number(lo),
                upperFence=as_number(hi),
                outside=int(np.count_nonzero(outside)),
            )
            for idx, flagged in zip(selected, outside, strict=True):
                self.point(
                    dict(
                        record=self.data["_id"][idx],
                        group=g,
                        value=values[idx],
                        outside=bool(flagged),
                    )
                )
        return result


def plain(v):
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    if isinstance(v, (tuple, list)):
        return [plain(x) for x in v]
    if isinstance(v, np.ndarray):
        return plain(v.tolist())
    if isinstance(v, np.generic):
        return plain(v.item())
    if isinstance(v, float):
        return real(v)
    return v


def execute(q, db, source, right):
    a = Analysis(q)
    try:
        with (
            warnings.catch_warnings(record=True) as caught,
            np.errstate(over="raise", invalid="raise", divide="raise"),
        ):
            warnings.simplefilter("always")
            estimates = plain(a.execute())
            if caught:
                raise Reject(
                    "NUMERICAL_WARNING", "The numerical library reported a problem. Review inputs."
                )
    except (ArithmeticError, linalg.LinAlgError):
        raise Reject("NUMERICAL_FAILURE", "Check scale, estimability and finite values.") from None
    a.result["hashes"]["core"] = digest(exact_bits(estimates))
    a.result["estimates"] = estimates
    return {"result": a.result}
