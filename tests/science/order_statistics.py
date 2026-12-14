"""Independent integer fixtures for quartiles surrounded by distant observations."""

# SPDX-License-Identifier: Apache-2.0
import json
from fractions import Fraction as Q

datum = 1 << 52
probabilities = [Q(i, 8) for i in range(9)]


def quantile(sample, p):
    # R type 7, using rational probabilities and order statistics.
    values = sorted(map(Q, sample))
    position = (len(values) - 1) * p
    lo = int(position)
    hi = min(lo + 1, len(values) - 1)
    return values[lo] + (position - lo) * (values[hi] - values[lo])


def expected(sample):
    assert all(int(float(x)) == x and -(2**63) <= x < 2**63 for x in sample)
    quantiles = [quantile(sample, p) for p in probabilities]
    first, middle, third = quantiles[2:7:2]
    width = third - first
    deviations = [abs(x - middle) for x in sample]
    mad = quantile(deviations, Q(1, 2))
    lower, upper = first - 3 * width / 2, third + 3 * width / 2
    outside = [i for i, x in enumerate(sample, 1) if x < lower or x > upper]
    return dict(
        source=list(map(str, sample)),
        quantiles=list(map(str, quantiles)),
        mad=str(mad),
        iqr=str(width),
        fences=[str(lower), str(upper)],
        outside=outside,
    )


def vectors():
    d = datum
    first = [0, d, d, d, d + 1, d + 1, d + 2, d + 3]
    boundary = [0, d - 1, d, d, d, d, d + 1, 2 * d]
    controls = {
        "single": [d + 1],
        "pair": [-d, d],
        "constant": [d] * 6,
        "nearby": [d, d + 1, d + 2, d + 5, d + 2, d + 5, d + 7, d + 8],
        "odd": [-d, d, d, d + 1, d + 3, d + 6, d * 2],
        "small": [0, 1, 2, 3, 4, 5, 6, 7],
    }
    mixed = {}
    for name, values in (("middle", first), ("boundary", boundary)):
        for factor in (1, -1, 16, -16):
            label = name + ("_negative" if factor < 0 else "_positive") + str(abs(factor))
            mixed[label] = [factor * x for x in values]
    result = {k: expected(v) for k, v in {**controls, **mixed}.items()}
    # On a step of one at d, the exact median d+1/2 lies between samples.
    assert result["middle_positive1"] == dict(
        source=list(map(str, first)),
        quantiles=list(
            map(str, [0, 7 * d // 8, d, d, d + Q(1, 2), d + 1, d + Q(5, 4), d + Q(17, 8), d + 3])
        ),
        mad="1/2",
        iqr="5/4",
        fences=[str(d - Q(15, 8)), str(d + Q(25, 8))],
        outside=[1],
    )
    # Both values immediately neighbouring d lie exactly on the fences.
    edge = result["boundary_positive1"]
    assert (edge["iqr"], edge["mad"]) == ("1/2", "1/2")
    assert edge["fences"] == [str(d - 1), str(d + 1)] and edge["outside"] == [1, 8]
    assert result["nearby"]["iqr"] == "15/4"
    assert result["pair"]["mad"] == str(d)
    for k, x in mixed.items():
        base = result[k.split("_")[0] + "_positive1"]
        assert result[k]["outside"] == base["outside"]
        for key in ("mad", "iqr"):
            assert Q(result[k][key]) == (16 if k.endswith("16") else 1) * Q(base[key])
        assert expected(x[::-1])["outside"] == [len(x) + 1 - i for i in base["outside"][::-1]]
    return dict(probabilities=list(map(str, probabilities)), groups=result)


if __name__ == "__main__":
    print(json.dumps(vectors(), sort_keys=True, indent=2))
