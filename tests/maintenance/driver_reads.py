"""A replaced WebDriver node can invalidate a read but must never replay an action."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "performance"))
from offline_browser import Driver, observed_run

stale = (404, {"error": "stale element reference"})
look = ("POST", "/elements")
found = (200, [{"key": "first"}])
visible = (200, True)
old = ("GET", "/element/first/displayed")


def exercise(trace, task, expected=None):
    driver = object.__new__(Driver)
    driver.path = ""
    with (
        patch("http.client.HTTPConnection") as connection,
        patch("offline_browser.time.sleep") as pause,
    ):
        client = connection.return_value
        calls = []

        def request(method, path, *ignored):
            assert trace, "Unexpected extra request"
            (action, address), (status, payload) = trace.pop(0)
            assert (method, path) == (action, address)
            calls.append(action)
            reply = client.getresponse.return_value
            reply.status = status
            reply.read.return_value = json.dumps({"value": payload}).encode()

        client.request.side_effect = request
        try:
            answer = task(driver)
        except (RuntimeError, TimeoutError) as error:
            assert expected is not None and isinstance(error, expected)
            assert not trace
        else:
            assert expected is None and answer == "/element/new"
        assert not trace and len(calls) == client.close.call_count == connection.call_count
        return pause.call_count


def check():
    one = dict(counts={"total": 7, "selected": 6, "used": 5}, core="a" * 64)
    payload = {"result": {"hashes": {"core": one["core"]}, "counts": one["counts"]}}
    assert observed_run(payload) == one
    for state in ("exact match", "different", "within tolerance"):
        payload["verification"] = {"state": state, "detail": "not recorded"}
        assert observed_run(payload) == {**one, "state": state}

    first = [(look, found), (old, stale)]
    later = [
        (look, (200, [{"key": "new"}])),
        (("GET", "/element/new/displayed"), visible),
    ]

    def query(d):
        return d.element("#review")

    assert exercise(first + later, query) == 1
    assert exercise([(look, found), (old, (200, False))] + later, query) == 1
    with patch("offline_browser.now", side_effect=[0.0, 0.1, 50.0]):
        assert exercise(first.copy(), query, TimeoutError) == 1
    for failure in [
        (404, {"error": "invalid session id"}),
        (404, {"error": "no such window"}),
        (500, {"error": "stale element reference"}),
        (404, {"error": "stale element reference in another frame"}),
    ]:
        assert exercise([(look, found), (old, failure)], query, RuntimeError) == 0
    assert exercise([(look, stale)], query, RuntimeError) == 0
    for method, endpoint, action in [
        ("POST", "click", lambda d: d.click("#review")),
        ("POST", "value", lambda d: d.fill("#review", "example")),
        ("GET", "text", lambda d: d.text("#review")),
    ]:
        trial = [(look, found), (old, visible), ((method, "/element/first/" + endpoint), stale)]
        assert exercise(trial, action, RuntimeError) == 0
    print("Replaced element lookup, original timeout and eight non-retry cases verified")


if __name__ == "__main__":
    check()
