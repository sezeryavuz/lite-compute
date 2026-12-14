"""Compare compatible estimates without hiding a definition change or a final-row edit."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path

from client import Client, service
from comparisons import welch
from domain import close, method_id
from models import factorial, recipe, schema
from playwright.sync_api import expect, sync_playwright
from replay_browser import enter, local, narrow
from transform import assay, assay_schema, clean


def exercise(browser, root):
    errors, seen, missing = [], [], []
    with service(root) as (host, code, _):
        c = Client(host, code)
        d = c.dataset("Assay decisions")
        source = c.upload(d, assay, assay_schema())
        v = c.transform(source, clean)
        nominal = c.fit(v, welch)
        reduced = c.fit(
            v, dict(welch, where=[*welch["where"], dict(column="sample", op="ne", value="008")])
        )
        close(reduced["result"]["estimates"]["estimate"], 4 / 3)
        close(reduced["result"]["estimates"]["df"], 3.2)
        pooled = c.fit(v, dict(welch, method=method_id("student"), commonVariance=True))
        reverse = c.fit(v, dict(welch, contrast=["A", "B"]))
        regrouped = c.fit(v, dict(welch, exploratory=True, family="Exploratory <b>family</b>"))
        micro = c.transform(source, [clean[0], dict(clean[1], to="ug/L")])
        relabel = c.fit(micro, welch)
        assert relabel["result"]["estimates"]["estimate"] == 2000

        page = local(browser, c, errors, seen)

        def fits(summary):
            narrow(page)
            overflow = summary.locator(".scroll").evaluate_all("""tables => tables
                .filter(t => t.clientWidth && t.scrollWidth > t.clientWidth + 1)
                .map(t => t.getAttribute("aria-label"))""")
            require("read without horizontal scrolling", not overflow)
            if overflow:
                print("overflow", *overflow, flush=True)

        def compare(name, before, after):
            enter(page, "Library")
            enter(page, name)
            enter(page, "Inspect " + after["id"][:8])
            enter(page, "Compare runs")
            page.locator("#reference").select_option(before["id"])
            enter(page, "Compare with current")
            summary = page.locator("#difference")
            expect(summary.get_by_text("What changed?", exact=True)).to_be_visible(timeout=45000)
            fits(summary)
            return summary

        def require(name, condition):
            if not condition:
                missing.append(name)
            print(name, "passed" if condition else "missing", flush=True)

        def rows(summary, name):
            return (
                summary.get_by_role("region", name=name, exact=True)
                .locator("tbody tr")
                .evaluate_all("rs=>rs.map(r=>Array.from(r.cells,c=>c.textContent))")
            )

        def terms(summary, name):
            return {r[0]: r[1:] for r in rows(summary, name)}

        detail = compare("Assay decisions", nominal, reduced)
        text = detail.inner_text()
        assert "Estimate changed from 2 to 1.333333 mg/L" in text
        require("filter changed", "sample different from 008" in text)
        named = detail.get_by_role("region", name="Contrast comparison")
        expect(named.get_by_role("columnheader", name="Current", exact=True)).to_have_count(1)
        require("row headers", named.get_by_role("rowheader").count() == 4)
        contrast = terms(detail, "Contrast comparison")
        require(
            "Welch interval and degrees of freedom",
            contrast.get("Degrees of freedom") == ["5", "3.2"] and "95% interval · mg/L" in contrast,
        )
        require(
            "full p-values",
            contrast.get("Two-sided p")
            == [str(r["result"]["estimates"]["p"]) for r in (nominal, reduced)],
        )
        require(
            "ordered group counts",
            terms(detail, "Group comparison")
            == {"B": ["4", "3", "13", "12.33333"], "A": ["3", "3", "11", "11"]},
        )
        for changed, title, words in (
            (pooled, "variance assumption", ["Welch", "Pooled variance"]),
            (reverse, "contrast direction", ["A minus B", "B minus A"]),
            (regrouped, "new family", ["Hypothesis family", "Exploratory <b>family</b>"]),
            (relabel, "prepared measure", ["mg/L", "ug/L", "level", "Reference unit", "Current unit"]),
        ):
            detail = compare("Assay decisions", nominal, changed)
            text = detail.inner_text()
            assert "Review the two estimates separately" in text
            assert "Estimate changed from" not in text and not rows(detail, "Contrast comparison")
            require(title, all(word in text for word in words))
            if changed is regrouped:
                assert not detail.locator("b").count()

        m = c.dataset("Factorial edit")
        sessions = []
        for delta in (0, 8):
            data = "".join(factorial(delta=delta)).encode()
            current = c.fit(c.upload(m, data, schema), recipe)
            assert current["result"]["counts"]["used"] == 120000
            estimates = [r["estimate"] for r in current["result"]["estimates"]["coefficients"]]
            close(estimates, [v + delta / 120000 for v in (10, 2, -3)])
            sessions.append(current)
        detail = compare("Factorial edit", *sessions)
        text = detail.inner_text()
        require("last observation", "120000" in text and "changed from 10 to 18" in text)
        fields = terms(detail, "Coefficient comparison")
        require(
            "three signed changes",
            fields
            == {
                "Intercept": ["mV", "10", "10.00007", "Increased"],
                "x": ["mV", "2", "2.000067", "Increased"],
                "z": ["mV", "-3", "-2.999933", "Increased"],
            },
        )
        extra = detail.get_by_text("Intervals and fit diagnostics", exact=True)
        if extra.count():
            extra.press("Enter")
            metrics = terms(detail, "Fit comparison")
            require(
                "diagnostic changes",
                "R²" in metrics and metrics.get("Influential observations") == ["0", "1"],
            )
            require("interval changes", len(rows(detail, "Coefficient intervals")) == 3)
            detail.get_by_text("Changed positions", exact=True).press("Enter")
            fits(detail)
            expect(detail.get_by_role("columnheader", name="Reference row")).to_have_count(1)
        else:
            require("diagnostic changes", False)

        # Repeat the same recipe. An exact comparison must remain readable.
        page.set_viewport_size(dict(width=1240, height=850))
        same = c.fit(v, welch)
        detail = compare("Assay decisions", nominal, same)
        expect(detail).to_contain_text("All compared layers match.")
        assert not rows(detail, "Group comparison") and not errors
        assert all(
            method == "GET" for method, path in seen if path.endswith(("/replays", "/jobs", "/exports"))
        )
        page.close()
    assert not missing, missing
    print("Selection, method, direction, converted units, exact repeat and final-row effects passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-effects-") as temp, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            exercise(browser, Path(temp) / "lab")
        finally:
            browser.close()
