"""Metadata-only, authorized catalogue filtering with pages of synthetic objects."""

# SPDX-License-Identifier: Apache-2.0
import time
from datetime import datetime, timezone
from urllib.parse import urlencode

from client import Client, lab, rights
from formats import col
from motion import raw, schema


def main():
    with lab() as a:
        first = a.post(
            "/datasets",
            dict(
                title="Transit",
                description="Internal clock",
                tags=["motion", "pairs"],
                rights=dict(rights, creator="Assembly", persistentId="marker-05"),
            ),
        )["id"]
        v = a.upload(first, raw, schema)
        limited = a.dataset(
            "Restricted", dict(rights, metadata=False, rows=False, results=False, originals=False)
        )
        a.upload(limited, b"id\nhidden-row-value\n", dict(format="csv", columns=[col("id", "id")]))
        other = a.dataset("Other synthetic example")
        x = a.upload(
            other,
            b"label,quantity\nhidden-row-value,2.3\n",
            dict(
                format="csv",
                columns=[col("label", "text"), col("quantity", "decimal", scale=1, unit="kg")],
            ),
        )

        def find(client=a, **filters):
            return {item["id"] for item in client.get("/datasets?" + urlencode(filters))["items"]}

        day = datetime.fromtimestamp(v["created"], timezone.utc).date().isoformat()
        assert first in find(**{"from": day, "to": day, "owner": "owner"})
        assert find(to="2001-01-01") == set()
        assert find(q="hidden-row-value") == set()
        assert find(creator="Assem") == find(tag="motion") == find(format="csv@1.0.0") == {first}
        assert find(q="marker-05") == find(q="internal clock") == find(q="distance") == {first}
        assert find(q=first) == find(q=v["id"]) == {first}
        assert find(q="kg") == find(q="quantity") == find(method="describe@1.0.1") == {other}
        assert find(method="ols1@1.0.0") == {first}
        assert find(rights="private") == {limited}
        assert find(format="csv", rights="metadata") == {other}
        m = a.get("/methods/pearson@1.0.1?version=" + x["id"])
        assert not m["available"] and "two numeric" in m["blocked"]
        assert not a.get("/methods/one@1.0.1?version=" + x["id"])["blocked"]
        assert "sampling key" in a.get("/methods/welch@1.0.1?version=" + x["id"])["blocked"]
        assert "dimensionless" in a.get("/methods/holm@1.0.0?version=" + x["id"])["blocked"]
        assert a.get("/methods?q=half%20credit&version=" + x["id"])["items"][0]["available"] is False
        a.get("/methods?q=a&q=b", expected=422)
        a.get("/methods?version=" + x["id"] + "&version=" + v["id"], expected=422)
        for query in (
            "from=bad",
            "from=2011-11-11&to=2011-11-10",
            "owner=any",
            "q=x&q=y",
            "method=ols1",
            "format=raw",
            "rights=any",
        ):
            a.get("/datasets?" + query, expected=422)
        token = a.post(
            "/clients", dict(grants=["catalog:read"], datasets=[first], expires=int(time.time()) + 120)
        )["token"]
        b = Client(a.host, bearer=token)
        assert find(b, offset=0, limit=1) == {first}
        assert find(b, offset=1, limit=1) == find(b, format="csv@1.0.0") == find(b, q="distance") == set()
        assert find(b, q="Transit") == {first}
        summaries = "/datasets/" + first + "/versions?view=summary"
        b.get(summaries, expected=403)
        a.get(summaries + "&view=full", expected=422)
        a.get(summaries + "extra", expected=422)
        token = a.post(
            "/clients", dict(grants=["data:read"], datasets=[first], expires=int(time.time()) + 120)
        )["token"]
        scoped = Client(a.host, bearer=token)
        assert scoped.get(summaries)["items"][0]["id"] == v["id"]
        scoped.get("/datasets/" + other + "/versions?view=summary", expected=404)
        a.post("/datasets/" + first + "/revoke")
        assert not find(b)
        scoped.get(summaries, expected=404)
        print("Version-aware catalogue filters, post-authorization pages and metadata boundaries passed")


if __name__ == "__main__":
    main()
