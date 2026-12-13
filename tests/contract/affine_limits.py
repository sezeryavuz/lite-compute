"""Keep a nonperfect association when its test statistic has no binary64 square."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys

from client import lab
from domain import close, col, independent, method_id, references


def series(c, power, df, sign):
    # Use exact powers of two in the stored columns. Neither vector is
    # constant. Vary the ratio up to the widest pair of finite exponents.
    large = 2.0 ** max(0, power - 1074)
    tiny = 2.0 ** (-min(1074, power))
    x = [-1, 0, 1, 0] + [0] * (df - 2)
    y = [-large, tiny, large, -tiny] + [0] * (df - 2)
    rows = [f"{i},{a},{sign * b!r}\n" for i, (a, b) in enumerate(zip(x, y, strict=True))]
    fields = [col("id", "id"), col("x", "int64", unit="1"), col("y", "float64", unit="1")]
    v = c.upload(
        c.dataset("Orthogonal perturbation"),
        ("id,x,y\n" + "".join(rows)).encode(),
        dict(format="csv", columns=fields, floatReview=True),
    )
    assert float(v["table"]["sample"][1][-1]) == sign * tiny
    return v


def request(inference=True):
    r = dict(method=method_id("pearson"), columns=["x", "y"], floatReview=True)
    if inference:
        r.update(inference=True, design=dict(independent, bivariateNormal=True))
    return r


def verify(p, df, power, sign, ref):
    assert p["n"] == df + 2 and p["estimate"] == sign and p["roundedToBoundary"] is True
    assert p["interval"] == [sign, sign] and p["df"] == df
    assert abs(p["logP"] - ref) <= 1e-6, (p.get("logP"), ref)
    if ref < math.log(sys.float_info.min):
        assert p["p"] is None and p["tail"] == "Below normal binary64 range"
    else:
        assert p["p"] > 0 and abs(math.log(p["p"]) - ref) <= 1e-6
    if df * 4**power <= int(sys.float_info.max) ** 2:
        close(p["statistic"], sign * math.sqrt(df) * 2.0**power)
    else:
        assert p["statistic"] is None and p["reason"]
        close(p["logAbsStatistic"], power * math.log(2) + math.log(df) / 2)


def check(c):
    failures = []
    pairs = 0
    for df in (2, 3, 6):
        for i, power in enumerate(map(int, references["rightAnglePowers"])):
            sign = -1 if (i + df) % 2 else 1
            v = series(c, power, df, sign)
            ref = references[f"rightAngle{df}"][i]
            if power in (1074, 2097):
                try:
                    r = c.fit(v, request(False))
                    e = r["result"]["estimates"]["pairs"][0]
                    assert e["estimate"] == sign and e["roundedToBoundary"]
                    assert not any(k in e for k in ("statistic", "p", "logP", "interval"))
                    assert "ROUNDED_CORRELATION" in r["result"]["warnings"]
                except (KeyError, AssertionError, TypeError) as exc:
                    print("Description", df, power, str(exc)[:120], flush=True)
                    failures.append((df, power, "description"))
            try:
                run = c.fit(v, request())
                p = run["result"]["estimates"]["pairs"][0]
                verify(p, df, power, sign, ref)
                if df == 2 and power in (511, 1074):
                    assert c.replay(v, c.export(run))["result"]["hashes"] == run["result"]["hashes"]
                pairs += 1
            except (KeyError, AssertionError, TypeError) as exc:
                print("Inference", df, power, str(exc)[:120], flush=True)
                failures.append((df, power, "inference"))
        print("df", df, "cumulative agreements", pairs, "problems", len(failures), flush=True)
    assert not failures and pairs == 45, failures
    print("45 Pearson tests and six estimates, including two exact replays")


if __name__ == "__main__":
    with lab() as c:
        check(c)
