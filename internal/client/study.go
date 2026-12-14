// SPDX-License-Identifier: Apache-2.0
package client

import (
	"encoding/base64"
	"net/url"
	"strconv"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func value(a Map, k string) string { v, _ := a[k].(string); return v }

func (c *connection) perform(name string, a Map) (Map, *fault) {
	t := find(name)
	if t == nil || !t.valid(a) {
		return nil, invalid
	}
	s, e := c.session()
	if e != nil || name == "discover" {
		return s, e
	}
	if t.write && s["writeEnabled"] != true {
		return nil, &fault{"WRITE_DISABLED", 403}
	}
	q := request{method: "GET", key: value(a, "operation"), match: value(a, "approval")}
	data, version, run := "/datasets/"+value(a, "dataset"), "/versions/"+value(a, "version"), "/runs/"+value(a, "run")
	offset, _ := a["offset"].(float64)
	limit, _ := a["limit"].(float64)
	if limit == 0 {
		limit = 5
	}
	params := url.Values{"offset": {strconv.Itoa(int(offset))}, "limit": {strconv.Itoa(int(limit))}}
	page := false
	effect := ""
	switch name {
	case "datasets":
		q.path = "/datasets"
		page = true
	case "versions":
		q.path = data + "/versions"
		params.Set("view", "summary")
		page = true
	case "inspect":
		q.path = version
	case "methods":
		q.path = "/methods"
		page = true
		for k, key := range map[string]string{"query": "q", "version": "version"} {
			if v := value(a, k); v != "" {
				params.Set(key, v)
			}
		}
	case "history":
		q.path = "/" + value(a, "kind")
		params.Set("dataset", value(a, "dataset"))
		page = true
	case "job":
		q.path = "/jobs/" + value(a, "job")
	case "cancel":
		q.path = "/jobs/" + value(a, "job") + "/cancel"
		q.method = "POST"
	case "result":
		q.path = run
	case "diagnostics":
		params.Set("view", "page")
		q.path = run + "/diagnostics?" + params.Encode()
	case "upload":
		b, err := base64.StdEncoding.Strict().DecodeString(value(a, "content"))
		if err != nil || len(b) < 1 || len(b) > 65536 {
			return nil, invalid
		}
		info := Map{"dataset": a["dataset"], "bytes": len(b), "sha256": Sum(b), "effect": "Transfer and retain original bytes in this library. Anyone with row access may inspect the data.", "payableUSD": 0}
		tag := Digest([]any{object(s["client"])["id"], info})
		if q.match == "" {
			info["approval"] = tag
			return info, nil
		}
		if q.match != tag {
			return nil, &fault{"REVIEW_CHANGED", 412}
		}
		q.match = ""
		q.method = "POST"
		q.path = data + "/drafts"
		q.body = b
	case "validate":
		q.method = "PUT"
		q.path = "/drafts/" + value(a, "draft") + "/schema"
		q.body = a["schema"]
		effect = "Freeze the reviewed schema and original as an immutable version, consuming this draft."
	case "freeze":
		q.method = "POST"
		q.path = data + "/versions"
		q.body = Map{"draft": a["draft"]}
	case "preview", "submit":
		q.method = "POST"
		q.body = a["recipe"]
		q.path = version + "/jobs"
		if name == "preview" {
			q.path = version + "/preview"
			effect = "Spend one job and save the result, diagnostics and reproducible recipe. Verify sampling assumptions separately."
		}
	case "prepare", "export", "replay":
		q.method = "POST"
		switch name {
		case "prepare":
			q.body = a["transform"]
			q.path = version + "/transforms"
			effect = "Save an immutable derived table and lineage. Source restrictions follow the result."
		case "export":
			q.body = Map{"audience": a["audience"], "mode": "receipt"}
			q.path = run + "/exports"
			effect = "Create a result-only receipt for this audience. No original bytes. No external delivery."
		case "replay":
			q.path = run + "/replays"
			effect = "Read original inputs without a cache, spend one job and save the comparison."
		}
		if q.match == "" {
			q.path += "/preview"
		} else {
			effect = ""
		}
	default:
		return nil, invalid
	}
	if page {
		q.path += "?" + params.Encode()
	}
	body, tag, err := c.send(q)
	if err != nil {
		return nil, err
	}
	if page {
		items, ok := body["items"].([]any)
		if !ok || len(items) > int(limit) {
			return nil, incompatible
		}
		for i, x := range items {
			if object(x) == nil {
				return nil, incompatible
			}
			if name == "datasets" {
				items[i] = selectKeys(object(x), "id title created")
			}
		}
		if name != "versions" && len(items) == int(limit) && body["nextOffset"] == nil {
			body["nextOffset"] = int(offset) + len(items)
		}
		return body, nil
	}
	switch name {
	case "upload", "validate", "freeze", "prepare", "inspect":
		// Sample rows never leave this projection. Keep preparation flags visible.
		if table := object(body["table"]); table != nil {
			delete(table, "sample")
		}
		delete(body, "origin")
		if raw := object(body["raw"]); raw != nil {
			body["raw"] = selectKeys(raw, "sha256 bytes")
		}
		delete(body, "membership")
		delete(body, "material")
	case "preview":
		p := object(body["population"])
		if p == nil {
			return nil, incompatible
		}
		delete(p, "diagnostics")
	case "diagnostics":
		items, valid := body["items"].([]any)
		if !valid || len(items) > int(limit) || body["run"] != a["run"] {
			return nil, incompatible
		}
		for i, x := range items {
			items[i] = selectKeys(object(x), "record fitted residual leverage cook influential")
		}
		body["sourcePageSha256"] = body["pageSha256"]
		delete(body, "pageSha256")
	case "submit", "job", "cancel":
		body = jobState(body)
	case "replay":
		if q.match != "" {
			body = jobState(body)
		}
	case "result":
		if r := object(body["result"]); r != nil {
			result := selectKeys(r, "counts hashes warnings estimates exclusions")
			result["method"] = object(body["recipe"])["method"]
			result["run"] = body["id"]
			result["version"] = body["version"]
			result["verification"] = body["verification"]
			result["environmentSha256"] = Digest(body["environment"])
			for k, v := range body {
				if strings.HasPrefix(k, "review") {
					result[k] = v
				}
			}
			body = result
		}
		if body["run"] != a["run"] || body["method"] == nil || body["counts"] == nil {
			return nil, incompatible
		}
	case "export":
		if q.match != "" {
			id := value(body, "id")
			if !identifier.MatchString(id) {
				return nil, incompatible
			}
			body["artifact"] = "/api/v1/exports/" + id + "/bundle"
		}
	}
	if effect != "" {
		if tag == "" {
			return nil, incompatible
		}
		body["effect"] = effect
		body["approval"] = tag
		body["payableUSD"] = 0
	}
	return body, nil
}
func jobState(body Map) Map {
	out := selectKeys(body, "id state run progress dataset version created")
	if e := object(body["error"]); e != nil {
		out["error"] = selectKeys(e, "code retryable")
	}
	return out
}

func (c *connection) call(name string, a Map) (Map, int) {
	data, err := c.perform(name, a)
	if err == nil && len(Canon(data)) > maxOutput {
		err = tooLarge
	}
	if err == nil {
		return Map{"schema": replyVersion, "ok": true, "data": data}, 0
	}
	return failure(err)
}
func failure(err *fault) (Map, int) {
	exit := 4
	switch {
	case err == invalid || err.code == "CONFIGURATION":
		exit = 2
	case err.status == 401 || err.status == 403 || err.status == 404:
		exit = 3
	case err.status == 429 || err.status >= 500:
		exit = 5
	case err.status == 0 || err.status < 400:
		exit = 6
	}
	return Map{"schema": replyVersion, "ok": false, "error": Map{"code": err.code, "status": err.status}}, exit
}
