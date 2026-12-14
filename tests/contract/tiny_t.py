"""Recover a finite Student cutoff when the probability has very few bits."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys

from client import lab
from domain import close, here, method_id
from quantiles import compute, probabilities

sys.path.insert(0, str(here))
from continuous import REF, TINY_DF, log_tail


def test(c):
    failures = []
    v = probabilities(c, REF["tinyP"])
    for key, df in TINY_DF.items():
        params = {"df": df}
        try:
            cutoffs = compute(c, v, "t", params)
            for p, r, expected in zip(REF["tinyP"], cutoffs, REF[key], strict=True):
                assert r["input"] == p
                close(r["value"], expected)
                assert abs(log_tail(key, r["value"], False) - math.log(p)) < 1e-6
        except AssertionError as exc:
            failures.append((df, "inverse", str(exc)[:120]))
        try:
            s = probabilities(c, REF[key])
            spec = dict(
                method=method_id("distribution"),
                distribution="t",
                operation="cdf",
                floatReview=True,
                parameters=params,
                response="target",
            )
            rows = c.fit(s, spec)["result"]["diagnostics"]
            for p, r in zip(REF["tinyP"], rows, strict=True):
                logp = r.get("logValue")
                assert logp is not None and abs(logp - math.log(p)) < 1e-6, (r, p)
                if logp < math.log(sys.float_info.min):
                    assert r["value"] is None and r["reason"] == "Below normal binary64 range"
                else:
                    assert r["value"] and abs(math.log(r["value"]) - logp) < 1e-6
        except AssertionError as exc:
            failures.append((df, "tail", str(exc)[:120]))
        print("tiny", df, "df", len(failures), "cumulative failures", flush=True)
    # For df=1 the cutoff has magnitude cot(pi*p). At the
    # smallest binary64 probability this exceeds the largest double.
    spec = dict(
        method=method_id("distribution"),
        distribution="t",
        operation="quantile",
        floatReview=True,
        parameters={"df": 1},
        response="target",
    )
    c.fit(v, spec, "NUMERICAL_FAILURE")
    assert not failures, failures
    print("16 finite Student cutoffs, 16 direct log tails and nonrepresentable cutoff refusal passed")


if __name__ == "__main__":
    with lab() as c:
        test(c)
