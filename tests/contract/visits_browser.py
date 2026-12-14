"""Trace a changed cell across reordered visits in both directions."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import visit_examples as ex
from client import Client, service
from compare_visits import filtered
from playwright.sync_api import expect, sync_playwright
from replay_browser import local, narrow
from variance_browser import pairs, table


def check(page, c):
    versions, means = ex.visits_study(c)
    signed = [c.fit(v, ex.ranked) for v in versions]
    repeated = filtered(c, ex.earlier[0])
    requests = []

    def capture(request):
        url = urlsplit(request.url)
        if url.path.endswith("/compare"):
            assert request.method == "GET"
            requests.append(parse_qs(url.query))

    page.on("request", capture)
    for width, step in ((320, 1), (1180, -1)):
        page.set_viewport_size(dict(width=width, height=810))
        page.emulate_media(color_scheme="dark" if width == 320 else "light")
        expected = ex.matched if step == 1 else ex.reversed_match
        old, current, _, _, before, after = next(e for e in expected if e[2] == "value")
        for runs in (means, signed):
            a, b = runs[::step]
            box = pairs(page, ex.title, a, b)
            assert requests[-1] == {"match": ["study"], "with": [b["id"]]}
            expect(box).to_contain_text("matched by unit id and visit arm")
            expect(box).to_contain_text(
                f"Reference row {old} → current row {current} · y (m) changed from {before} to {after}."
            )
            expect(box).not_to_contain_text("positions only")
            box.get_by_text("Changed positions", exact=True).press("Enter")
            changes = table(box, "Record changes")
            assert changes == [
                [str(i), str(j), "Row moved" if op == "moved" else "y (m)", str(x), str(y)]
                for i, j, op, _, x, y in expected
            ], changes
            narrow(page)
        box = pairs(page, "Excluded visits", *repeated[::step])
        expect(box).to_contain_text("The unit and visit combination was missing, blank or repeated.")
        text = box.inner_text()
        assert text.index("positions only") < text.index("Position 1")
        expect(box).not_to_contain_text("matched by")
        expect(box).not_to_contain_text("Row moved")
        narrow(page)
        print(width, "keyboard matched and unverified visit comparisons passed")
    assert len(requests) == 6


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-visits-browser-") as tmp,
        service(Path(tmp) / "library") as (host, code, _),
        sync_playwright() as pw,
    ):
        c = Client(host, code)
        browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            errors, seen = [], []
            page = local(browser, c, errors, seen)
            check(page, c)
            assert not errors
            assert all(method == "GET" for method, path in seen if "/runs/" in path)
        finally:
            browser.close()
