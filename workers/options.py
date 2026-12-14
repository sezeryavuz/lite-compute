# SPDX-License-Identifier: Apache-2.0
"""Validate the scientific contract before reading the selected population."""

import math
from decimal import Decimal

from common import fields, identifier, need, unit
from readers import NUMBER, NUMBERS
from units import valid_unit

PAIRED = {"paired", "signed_rank"}
TWO_ARM = {"welch", "student", "mann_whitney", "yuen"}
OMNIBUS = {"anova", "welch_anova", "kruskal", "tukey", "games_howell"}
COMPARISONS = TWO_ARM | PAIRED | OMNIBUS | {"one"}
MODELS = {"linear", "hc3"}
REVISED = {
    "bh",
    "profile",
    "dot",
    "mann_whitney",
    "signed_rank",
    "kruskal",
    "spearman",
    "fisher",
}


def current_version(key):
    if key == "distribution":
        return "1.0.5"
    if key == "pearson" or key in MODELS:
        return "1.0.4"
    if key in {"anova", "welch_anova", "one"}:
        return "1.0.3"
    if key in {"describe", "covariance", "paired", "welch", "student", "yuen"}:
        return "1.0.2"
    return "1.0.1" if key in REVISED else "1.0.0"


ASSOCIATIONS = {"covariance", "pearson", "spearman"}
INFERENCE = COMPARISONS | MODELS | {"chi_square", "fisher", "wilson"}
BASE = {"method", "design", "missing", "where", "floatReview", "family", "exploratory"}

PARAMS = {
    "profile": {"columns", "group"},
    "frequency": {"response", "group"},
    "wilson": {"response", "event", "confidence"},
    "describe": {"response", "group", "ddof", "quantiles"},
    "moments": {"response", "group", "ddof"},
    "dot": {"x", "y"},
    "norm": {"x"},
    "fisher": {"response", "group", "event", "contrast", "fixedMargins", "confidence"},
    "chi_square": {"response", "group"},
    "one": {"response", "null", "nullUnit", "alternative", "confidence"},
    "holm": {"columns", "dependence", "hypotheses", "inputKind", "marginal"},
    "bh": {"columns", "dependence", "hypotheses", "inputKind", "marginal"},
    "distribution": {"distribution", "response", "operation", "parameters", "quantileUnit"},
    "pearson": {"columns", "inference", "confidence"},
    "spearman": {"columns", "inference"},
    "covariance": {"columns", "inference"},
}
for name in MODELS:
    PARAMS[name] = {"response", "predictors", "squares", "interactions", "references", "confidence"}
for name in TWO_ARM | PAIRED:
    PARAMS[name] = {"response", "group", "contrast", "alternative"}
    if name == "signed_rank":
        PARAMS[name] |= {"symmetry", "precision"}
    elif name != "mann_whitney":
        PARAMS[name].add("confidence")
    if name in {"student", "welch"}:
        PARAMS[name].add("commonVariance")
for name in OMNIBUS:
    PARAMS[name] = {"response", "group", "commonVariance"}
    if name != "kruskal":
        PARAMS[name].add("confidence")

FLAGS = {"replicate", "block", "cluster", "weight", "dependent", "ordered", "censoring"}
NOTES = {"frame", "target", "assignment", "confounders", "bias", "influence", "extrapolation"}


def text(value):
    return isinstance(value, str) and bool(value.strip()) and "\x00" not in value


def decimal_value(value, code):
    need(
        type(value) in (int, float, str) and len(str(value)) <= 128 and NUMBER.fullmatch(str(value)),
        code,
        "Supply a decimal number without separators or extra text.",
    )
    exact = Decimal(str(value))
    converted = float(exact)
    need(
        math.isfinite(converted) and (not exact or converted != 0),
        code,
        "The requested number does not have a finite, nonzero representation.",
    )
    return exact


def design(r, k, cols):
    d = r.get("design", {"kind": "unknown"})
    fields(
        d,
        ["kind"],
        FLAGS | NOTES | {"unitKey", "allocation", "independent", "visit", "bivariateNormal", "studyType"},
    )
    need(
        d["kind"]
        in (
            "unknown",
            "independent",
            "paired",
            "repeated",
            "clustered",
            "weighted",
            "series",
            "descriptive",
        ),
        "DESIGN",
    )
    need(d.get("studyType", "unknown") in ("unknown", "observational", "assigned"), "DESIGN")
    for key in ("independent", "bivariateNormal"):
        need(key not in d or type(d[key]) is bool, "DESIGN")
    for key in FLAGS.intersection(d):
        need(
            type(d[key]) is bool or text(d[key]),
            "DESIGN",
            "Use a flag or identify the source of dependence.",
        )
    for key in NOTES.intersection(d):
        need(type(d[key]) is str and "\x00" not in d[key], "DESIGN")
    for key in ("unitKey", "visit", "allocation"):
        need(type(d.get(key, "")) is str, "DESIGN")
    if d.get("unitKey"):
        need(d["unitKey"] in cols, "UNIT_KEY")
    if d.get("visit"):
        need(d["visit"] in cols, "VISITS")
    if d.get("censoring"):
        need(
            k in ("profile", "frequency"), "CENSORED", "A censoring model or reviewed subset is required."
        )
    if k not in INFERENCE and not r.get("inference"):
        return
    need(
        d["kind"] == ("paired" if k in PAIRED else "independent")
        and d.get("independent") is True
        and text(d.get("allocation"))
        and d.get("unitKey")
        and not any(d.get(t) for t in FLAGS),
        "DESIGN",
        "Confirm independent sampling or assignment units. Dependence requires another design.",
    )
    key = cols[d["unitKey"]]
    need(
        key["type"] != "bool" and unit(key) != "mixed",
        "UNIT_KEY",
        "Choose a unique sampling key separate from the group and measurements.",
    )
    if k in PAIRED:
        need(
            d.get("visit") == r.get("group") and d.get("visit"),
            "VISITS",
            "Choose two ordered visits and a subject key.",
        )
    else:
        need(not d.get("visit"), "DESIGN", "Do not treat visits as independent units.")
    if k in {"student", "tukey", "anova"}:
        need(
            r.get("commonVariance") is True,
            "VARIANCE",
            "Justify a common variance before using this method.",
        )
    else:
        need(
            r.get("commonVariance", False) is False,
            "VARIANCE",
            "This procedure does not pool a common variance.",
        )
    if k == "signed_rank":
        need(
            r.get("symmetry") is True and type(r.get("precision")) is int and 0 <= r["precision"] <= 15,
            "SYMMETRY",
        )
    if k == "fisher":
        need(r.get("fixedMargins") is True, "MARGINS", "Confirm fixed margins and group direction.")
    if k == "pearson" and r.get("inference"):
        need(
            d.get("bivariateNormal") is True,
            "NORMALITY",
            "Confirm bivariate normal sampling for the interval.",
        )


def method_options(r, k, cols):
    fields(r, ["method"], BASE | PARAMS[k])
    for name in ("floatReview", "exploratory", "inference"):
        need(name not in r or type(r[name]) is bool, "RECIPE", "Review boolean choices.")
    need(
        r.get("alternative", "two-sided") == "two-sided" and str(r.get("confidence", "0.95")) == "0.95",
        "CONVENTION",
    )
    need("family" not in r or text(r["family"]), "FAMILY")
    need("group" not in r or identifier(r["group"]), "GROUP")
    for name in ("x", "y", "response"):
        if name in PARAMS[k]:
            need(identifier(r.get(name)) and r[name] in cols, "COLUMNS")
    if k in ("wilson", "fisher"):
        need(text(r.get("event")), "EVENT")
    if k in {"one"}:
        decimal_value(r.get("null"), "REFERENCE")
        need(
            r.get("nullUnit") == unit(cols[r["response"]]),
            "UNIT",
            "State the reference in the response unit.",
        )
    if k in ("moments", "describe"):
        need(type(r.get("ddof", 1)) is int and r.get("ddof", 1) in (0, 1), "DIVISOR")
    if "quantiles" in r:
        q = r["quantiles"]
        need(
            type(q) is list
            and 0 < len(q) <= 100
            and all(
                0 <= (p := decimal_value(v, "QUANTILES")) <= 1 and (p == 1 or float(p) < 1) for v in q
            ),
            "QUANTILES",
        )
    if k in ASSOCIATIONS:
        if r.get("inference"):
            need(
                k == "pearson",
                "PERMUTATION_REQUIRED" if k == "spearman" else "INFERENCE",
                "Only Pearson supports a reviewed interval. Keep this coefficient descriptive.",
            )
        else:
            need("confidence" not in r, "INFERENCE", "An interval needs a reviewed design.")
    if k in {"holm", "bh"}:
        ids = r.get("hypotheses")
        need(
            text(r.get("family"))
            and type(ids) is list
            and 1 <= len(ids) <= 1000
            and all(text(v) for v in ids)
            and len(set(ids)) == len(ids)
            and not r.get("where"),
            "FAMILY",
            "Specify every raw test ID in row order. No family subsets.",
        )
        need(
            r.get("inputKind", "ordinary") == "ordinary",
            "DOUBLE_ADJUSTMENT",
            "Only ordinary unadjusted test probabilities are admissible. A simultaneous procedure already controls its family.",
        )
        if "marginal" in r:
            interval = r["marginal"]
            fields(interval, ["lower", "upper", "level"])
            need(
                str(interval["level"]) == "0.95",
                "CONVENTION",
                "Identify endpoints of the original marginal 95% intervals.",
            )
            endpoints = [interval["lower"], interval["upper"]]
            need(
                all(identifier(i) and i in cols and cols[i]["type"] in NUMBERS for i in endpoints)
                and endpoints[0] != endpoints[1]
                and r.get("columns") not in ([endpoints[0]], [endpoints[1]]),
                "INTERVAL",
                "Select two numeric endpoint columns separate from the raw probabilities.",
            )
            need(
                unit(cols[endpoints[0]]) == unit(cols[endpoints[1]]) != "mixed",
                "UNIT",
                "Each interval must use a single declared unit.",
            )
        if k == "bh" or "dependence" in r:
            need(r.get("dependence") in ("independent", "positive"), "DEPENDENCE")
    if k == "distribution":
        distribution_options(r, cols[r["response"]])
    design(r, k, cols)


def distribution_options(r, column):
    family = r.get("distribution")
    op = r.get("operation")
    params = r.get("parameters")
    need(op in ("density", "cdf", "survival", "quantile"), "OPERATION")
    names = {
        "norm": ["location", "scale"],
        "t": ["df"],
        "chisq": ["df"],
        "f": ["df1", "df2"],
        "binom": ["n", "probability"],
        "pois": ["mean"],
    }
    need(
        type(family) is str
        and family in names
        and type(params) is dict
        and sorted(params) == sorted(names[family]),
        "PARAMETERS",
    )
    values = [decimal_value(params[key], "PARAMETERS") for key in names[family]]
    if family == "norm":
        need(values[1] > 0, "SCALE", "Scale must be positive.")
    elif family == "binom":
        n, prob = values
        need(
            n == n.to_integral_value()
            and 1 <= n <= 10**9
            and 0 <= prob <= 1
            and not (prob < 1 and float(prob) == 1),
            "PARAMETERS",
        )
    else:
        need(min(values) > 0, "PARAMETERS", "Degrees of freedom and Poisson mean must be positive.")
    if op == "quantile" or family != "norm":
        need(
            unit(column) == "1",
            "UNIT",
            "Use dimensionless probabilities, standardized scores and counts.",
        )
    if "quantileUnit" in r:
        output = r["quantileUnit"]
        need(family == "norm" and op == "quantile" and valid_unit(output) and output != "mixed", "UNIT")


def check_input(k, r, value, record):
    """Check declared support on the stored value before binary projection."""
    x = Decimal(str(value))
    binary = float(x)
    if k in ("holm", "bh"):
        need(
            0 < x <= 1 and 0 < binary <= 1 and (x == 1 or binary < 1),
            "P_VALUES",
            "Supply one resolved, unadjusted probability per hypothesis.",
            records=[record],
        )
        return
    family = r["distribution"]
    if r["operation"] == "quantile":
        need(
            0 < x < 1 and 0 < binary < 1,
            "PROBABILITY",
            "Use a probability strictly between zero and one at working precision.",
            records=[record],
        )
    elif family in ("chisq", "f", "binom", "pois"):
        need(
            x >= 0
            and (family not in ("binom", "pois") or x == x.to_integral_value() == binary and x <= 2**53)
            and (family != "binom" or x <= Decimal(str(r["parameters"]["n"]))),
            "SUPPORT",
            "Check support and enter exactly representable integer counts for discrete distributions.",
            records=[record],
        )


def model_terms(r, cols):
    predictors = r["predictors"]
    refs = r.get("references", {})
    need(type(refs) is dict and set(refs) <= set(predictors), "REFERENCE")
    squares = r.get("squares", [])
    need(
        type(squares) is list
        and all(identifier(i) and i in predictors and i not in refs for i in squares)
        and len(set(squares)) == len(squares),
        "SQUARE",
        "Choose distinct numeric predictors for squares.",
    )
    terms = set()
    for key in predictors:
        if key in refs:
            labels = cols[key].get("levels", [])
            need(2 <= len(labels) <= 32 and refs[key] in labels, "REFERENCE")
            terms.update(key + "[" + label + "]" for label in labels if label != refs[key])
        else:
            need(
                cols[key]["type"] in NUMBERS,
                "REFERENCE",
                "Select a reference for each categorical predictor.",
            )
            terms.add(key)
    need(
        "Intercept" not in terms, "TERM_LABEL", "Rename the predictor that conflicts with the intercept."
    )
    terms.update(i + "^2" for i in squares)
    interactions = r.get("interactions", [])
    need(type(interactions) is list and len(interactions) <= 31, "INTERACTION")
    seen = set()
    labels = terms.copy()
    for term in interactions:
        need(
            type(term) is list
            and len(term) == 2
            and all(type(t) is str and t in terms for t in term)
            and len(set(term)) == 2
            and frozenset(term) not in seen,
            "INTERACTION",
            "Specify each interaction once using two declared terms.",
        )
        label = "*".join(term)
        need(
            label not in labels and "*".join(reversed(term)) not in labels,
            "TERM_LABEL",
            "An interaction name is ambiguous. Rename the columns or levels.",
        )
        labels.add(label)
        seen.add(frozenset(term))
    need(
        1 + len(terms) + len(seen) <= 32,
        "DESIGN_WIDTH",
        "Use at most 32 design columns including the intercept.",
    )
