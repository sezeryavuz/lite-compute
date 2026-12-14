"""Review a retained regression with a scale-dependent precision failure."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys
import tempfile
from pathlib import Path

from client import Client, service
from domain import method_id
from regression_scale import compare_fit, read, spec, upload
from review_record import review_record, review_screen


def seed(root, old, method):
    with service(root, executable=old) as (host, code, _):
        c = Client(host, code)
        v = upload(c, 0, -530, "noise")
        original = c.fit(v, dict(spec(method), method=method + "@1.0.3"))
        prior = original["result"]["estimates"]
        assert abs(math.ldexp(prior["residualSD"], 530) - math.sqrt(4 / 3)) > 1e-6
        return v, original, c.export(original)


def inspect(root, old, new, method):
    v, saved, package = seed(root, old, method)
    with service(root, False, executable=new) as (host, code, _):
        c = Client(host, code)
        result = review_record(c, v, saved, package, method_id(method))
        a, b = saved["result"]["hashes"], result["result"]["hashes"]
        changed = {k for k, h in a.items() if b[k] != h}
        assert {"estimates", "recipe", "method", "core"} <= changed
        assert changed <= {"estimates", "recipe", "method", "core", "summary", "diagnostics", "warnings"}
        compare_fit(result["result"], method, 0, -530, "noise", read())
        assert result["result"]["estimates"]["workingExponents"] == dict(
            response=-528, predictors={"x": 0}
        )
        print(method, "retained, replaced with review and independently replayed", sorted(changed))


if __name__ == "__main__":
    old, new = (Path(p).resolve(strict=True) for p in sys.argv[1:])
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-regression-") as folder:
        for key in ("linear", "hc3"):
            inspect(Path(folder) / key, old, new, key)
            ui = Path(folder) / ("browser-" + key)
            seed(ui, old, key)
            review_screen(
                ui,
                new,
                key + "@1.0.3",
                method_id(key),
                "Extreme measurement units",
                "Scale factors",
                cells=("Predictor · x", "-528"),
            )
            print(key, "keyboard review and binary scaling at 320 pixels verified")
