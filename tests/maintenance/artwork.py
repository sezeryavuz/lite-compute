# SPDX-License-Identifier: Apache-2.0
"""Match original diagrams and the first README element to the verified fixture."""

import base64
import binascii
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
fallback = picture
assert "alt=" in picture and "LiteCompute" in picture and "five" in picture
prefix = json.loads(Path("testdata/vectors.json").read_text())["core"][0][:12]
assert prefix in readme
data = list(csv.reader(Path("web/examples/motion.csv").read_text().splitlines()))
pairs = [[str(i), str(2 * i)] for i in range(5)]
assert data[1:6] == pairs

for asset in assets.glob("*.png"):
    png(asset.read_bytes())
    assert asset.name in readme
# Refuse an oversized header even with its correct checksum. A broken
# checksum, a repeated header chunk and extra bytes must also be caught
# before any browser sees those bytes.
sample = (assets / "narrow.png").read_bytes()
header = b"IHDR" + (4097).to_bytes(4, "big") + sample[20:29]
huge = sample[:12] + header + binascii.crc32(header).to_bytes(4, "big") + sample[33:]
for invalid in (huge, sample[:-1] + bytes([sample[-1] ^ 1]), sample[:33] + sample[8:], sample + b"x"):
    try:
        png(invalid)
    except AssertionError:
        continue
    raise AssertionError("Invalid capture accepted")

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


def check_capture(page, path):
    # Compare the distinctive 30-row band across the header with the rest
    # of the image. A browser capture tiled after a resize repeats it exactly.
    data = base64.b64encode(path.read_bytes()).decode()
    width, height, valid = page.evaluate(
        """async src=>{
      const img=new Image();
      img.src=src;
      await img.decode();
      const canvas=document.createElement("canvas");
      const w=canvas.width=img.naturalWidth, h=canvas.height=img.naturalHeight;
      const context=canvas.getContext("2d");
      context.drawImage(img,0,0);
      const pixels=new Uint32Array(context.getImageData(0,0,w,h).data.buffer);
      const band=pixels.slice(32*w,62*w);
      let unique=new Set(band).size>32;
      for(let y=62;y<=h-30&&unique;y++){
        const i=y*w;
        if(band.every((c,k)=>pixels[i+k]===c))unique=false;
      }
      return [w,h,unique];
    }""",
        "data:image/png;base64," + data,
    )
    assert width == (320 if path.stem == "narrow" else 1180)
    assert height >= 700
    assert valid, "Check for a blank or repeated header in " + path.name


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
    try:
        tab = browser.new_page()
        tab.route("**/*", lambda route: route.abort())
        names = {"assay", "correction", "exclusions", "export", "factorial", "narrow", "replay"}
        assert {p.stem for p in assets.glob("*.png")} == names
        for name in sorted(names):
            check_capture(tab, assets / (name + ".png"))
        tab.close()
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
                # The network is blocked. Verify the accessible name even
                # when the selected alternative cannot be displayed.
                page.set_content('<base href="https://offline.invalid/">' + fallback)
                broken = page.get_by_role(
                    "img", name=re.compile(r"LiteCompute.*five.*two metres.*replay")
                )
                assert broken.count() == 1 and broken.evaluate("e => e.complete && !e.naturalWidth")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.close()
    finally:
        browser.close()
print(
    "Verified seven captures, diagrams, digest, points, captions and four responsive hero variants with and without images"
)
