# SPDX-License-Identifier: Apache-2.0
"""Match original diagrams and the first README element to the verified fixture."""

import base64
import csv
import json
import re
import xml.etree.ElementTree as xml
from pathlib import Path

from playwright.sync_api import sync_playwright
from repository import png

assets = Path("docs/assets")
readme = Path("README.md").read_text()
picture = re.match(r"<picture>.*?</picture>", readme, re.S)[0]
assert "alt=" in picture and "LiteCompute" in picture and "five" in picture
prefix = json.loads(Path("testdata/vectors.json").read_text())["core"][0][:12]
assert prefix in readme
data = list(csv.reader(Path("web/examples/motion.csv").read_text().splitlines()))
pairs = [[str(i), str(2 * i)] for i in range(5)]
assert data[1:6] == pairs

for asset in assets.glob("*.png"):
    png(asset.read_bytes())
    assert asset.name in readme
for asset in assets.glob("*.svg"):
    source = asset.read_text()
    assert "<!" not in source.replace("<!--", "")
    tree = xml.fromstring(source)
    allowed = {"svg", "title", "desc", "rect", "path", "circle", "g", "text"}
    for node in tree.iter():
        assert node.tag.split("}")[-1] in allowed
        assert not any("url(" in v or "://" in v for v in node.attrib.values())
    assert tree.get("role") == "img"
    if not asset.name.startswith("hero"):
        continue
    narrow = "narrow" in asset.name
    assert tree.get("viewBox") == ("0 0 480 570" if narrow else "0 0 1600 420")
    text = [t.text for t in tree.findall("{*}text")]
    assert text[:3] == ["LiteCompute", "s", "m"] and source.count("LiteCompute") == 1
    assert text[3:13] == sum(pairs, [])
    points = [(int(c.get("cx")), int(c.get("cy"))) for c in tree.findall("{*}circle")]
    assert len(points) == 6
    x, y = points[0]
    dx, dy = points[1][0] - x, points[1][1] - y
    assert dx > 0 > dy
    assert points[:5] == [(x + i * dx, y + i * dy) for i in range(5)]
    assert "y = 2x" in text and "5 pairs · 2 m/s · replay matched" in text
    assert prefix + "…" in text and "Core SHA-256 · abbreviated" in text
    location = str(asset)
    assert location in picture
    picture = picture.replace(
        location, "data:image/svg+xml;base64," + base64.b64encode(asset.read_bytes()).decode()
    )

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
    try:
        for width in (320, 1024):
            for mode in ("light", "dark"):
                page = browser.new_page(viewport={"width": width, "height": 680}, color_scheme=mode)
                page.route("**/*", lambda route: route.abort())
                page.set_content("<style>body{margin:0}</style>" + picture)
                info = page.locator("img").evaluate(
                    """el=>[el.currentSrc,el.naturalWidth,el.width,el.alt]"""
                )
                svg = base64.b64decode(info[0].split(",")[1]).decode()
                assert info[1] == (480 if width == 320 else 1600)
                assert ("#10272a" in svg) == (mode == "dark")
                assert info[2] == width and "replay" in info[3]
                page.set_content("<style>body{margin:0}svg{width:100%;height:auto}</style>" + svg)
                assert page.evaluate(
                    """()=>[...document.querySelectorAll("text")].every(el=>{
                      const b=el.getBoundingClientRect()
                      return b.left>=0 && b.right<=innerWidth
                    })"""
                ), (mode, width)
                page.close()
    finally:
        browser.close()
print("Diagram checks, digest, points, captions and four responsive hero variants passed")
