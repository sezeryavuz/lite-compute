# SPDX-License-Identifier: Apache-2.0
"""Keep version lists bounded without losing an older measurement."""

from client import lab
from formats import col


def exercise(c):
    dataset = c.dataset("Version window")
    base = "/datasets/" + dataset + "/versions"
    schema = dict(format="csv", columns=[col("notes", "text")])
    ids = []
    # Each full profile includes a large sample. A list of selectors never
    # needs the source text. Only full, authorized metadata may include it.
    body = b"notes\nprivate-marker-" + b"z" * (240 * 1024) + b"\n"
    for i in range(21):
        v = c.upload(dataset, body, schema)
        assert len(v["table"]["sample"][0][0]) > 240 * 1024
        ids.append(v["id"])
    short = c.get(base + "?view=summary&limit=200")
    assert [x["id"] for x in short["items"]] == ids[::-1]
    assert all(x["prepared"] and x["original"] and x["rows"] == 1 for x in short["items"])
    assert "private-marker" not in str(short) and "nextOffset" not in short
    for view, limit in [("summary", 4), ("full", 200)]:
        ids_seen = []
        pages = 0
        while True:
            page = c.get(base + f"?view={view}&limit={limit}&offset={len(ids_seen)}")
            pages += 1
            assert 0 < len(page["items"]) <= limit
            if view == "full":
                assert len(page["items"]) < 18
            ids_seen.extend(v["id"] for v in page["items"])
            if "nextOffset" not in page:
                break
            assert page["nextOffset"] == len(ids_seen) and len(ids_seen) < len(ids)
        assert ids_seen == ids[::-1] and pages >= 2
    assert c.get(base + "?offset=21") == {"items": []}
    print("21 large sample previews, short reads, scoped selector fields and complete pagination passed")


if __name__ == "__main__":
    with lab() as c:
        exercise(c)
