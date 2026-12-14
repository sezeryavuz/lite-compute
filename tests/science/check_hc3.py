# SPDX-License-Identifier: Apache-2.0
"""Independent statsmodels cross-check using only synthetic constants and frozen R output."""

import math
import sys
from pathlib import Path

if len(sys.argv) != 2:
    raise SystemExit("Supply the directory of the isolated verification packages")
root = Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0, str(root))
import numpy as np  # noqa: E402
import scipy  # noqa: E402
import statsmodels.api as sm  # noqa: E402

if (np.__version__, scipy.__version__, sm.__version__) != ("2.5.0", "1.18.0", "0.15.0"):
    raise SystemExit("Check the verification lock")
assert all(Path(m.__file__).is_relative_to(root) for m in (np, scipy, sm))
folder = Path(__file__).resolve().parent
expected = {
    k: list(map(float, v))
    for file in ("reference.tsv", "secondary.tsv")
    for k, *v in (line.split() for line in (folder / file).read_text().splitlines())
}


def compare(actual, label):
    worst = 0
    for x, y in zip(actual, expected[label], strict=True):
        error = abs(x - y)
        assert math.isfinite(x) and error <= 1e-12 + 1e-10 * abs(y)
        worst = max(worst, error)
    print(label, "maximum absolute difference", float(worst))


small = sm.OLS([5, 4, 4, 6, 8, 9], sm.add_constant(np.arange(1, 7)), missing="raise").fit(method="pinv")
compare(small.HC3_se, "hc3")
compare(small.HC3_se, "sandwichHC3")
y = [5, 2, 3, 7, 10, 9, 4, 7, 12, 18, 3, 1, 4, 6, 11, 7, 5, 9, 11, 16]


def terms(row):
    value = row % 5 - 2
    treatment = (row // 5) % 2
    return [1, value, treatment, value * value, value * treatment]


fit = sm.OLS(y, [terms(i) for i in range(len(y))], missing="raise").fit(method="pinv")
compare([*fit.params, *fit.bse, fit.rsquared, fit.ssr], "expanded")
compare(fit.HC3_se, "expandedHC3")
