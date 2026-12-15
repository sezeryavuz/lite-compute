// SPDX-License-Identifier: Apache-2.0

// Package client provides a bounded REST client shared by the CLI and stdio
// adapter. It never opens a library, executes a recipe or reads provider keys.
package client

import (
	"bytes"
	"crypto/tls"
	"io"
	"net/http"
	"net/url"
	"os"
	"regexp"
	"strconv"
	"strings"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

const Version = "1.0.0"
const maxInput = 128 * 1024
const maxOutput = 48 * 1024
const replyVersion = "litecompute.client/v1"

type connection struct {
	base, token string
	write       bool
	http        *http.Client
}

var credential = regexp.MustCompile("^[A-Z2-7]{52}$")
var apiCode = regexp.MustCompile("^[A-Z][A-Z0-9_]{0,63}$")
var review = regexp.MustCompile("^[0-9a-f]{64}$")

func connect(profile string, write bool) *connection {
	base := os.Getenv("LITECOMPUTE_URL")
	token := os.Getenv("LITECOMPUTE_TOKEN")
	if base == "" && profile == "local" {
		base = "http://127.0.0.1:8761"
	}
	u, err := url.Parse(base)
	if err != nil || u.User != nil || u.Hostname() == "" || base != u.Scheme+"://"+u.Host ||
		strings.ContainsAny(u.Host, "\\% \t") || !credential.MatchString(token) {
		return nil
	}
	if profile == "local" {
		port, e := strconv.Atoi(u.Port())
		if u.Scheme != "http" || u.Hostname() != "127.0.0.1" || e != nil || port < 1 || port > 65535 {
			return nil
		}
	} else if profile != "hosted" || u.Scheme != "https" {
		return nil
	}
	conf := &tls.Config{MinVersion: tls.VersionTLS12}
	if dir, enabled := os.LookupEnv("LITECOMPUTE_MTLS_DIR"); enabled {
		if profile != "hosted" {
			return nil
		}
		conf = paired(dir)
		if conf == nil {
			return nil
		}
	}
	return &connection{base + "/api/v1", token, write, &http.Client{
		Timeout:       125 * time.Second,
		Transport:     &http.Transport{TLSClientConfig: conf, MaxResponseHeaderBytes: 32768, DisableCompression: true, MaxConnsPerHost: 1, IdleConnTimeout: 15 * time.Second},
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	}}
}

type fault struct {
	code   string
	status int
}

var invalid = &fault{"INVALID_ARGUMENT", 0}
var incompatible = &fault{"INCOMPATIBLE_SERVICE", 0}
var unavailable = &fault{"UNAVAILABLE", 0}
var tooLarge = &fault{"RESPONSE_LIMIT", 0}

type request struct {
	method, path string
	body         any
	key, match   string
}

func (c *connection) send(q request) (Map, string, *fault) {
	var data []byte
	raw, file := q.body.([]byte)
	if file {
		data = raw
	} else if q.body != nil {
		data = Canon(q.body)
	}
	req, e := http.NewRequest(q.method, c.base+q.path, bytes.NewReader(data))
	if e != nil {
		return nil, "", invalid
	}
	req.Header.Set("Authorization", "Bearer "+c.token)
	if q.method != "GET" {
		key := q.key
		if key == "" {
			key = ID()
		}
		req.Header.Set("Idempotency-Key", key)
		if q.match != "" {
			req.Header.Set("If-Match", strconv.Quote(q.match))
		}
		if file {
			req.Header.Set("X-Content-SHA256", Sum(raw))
		} else if data != nil {
			req.Header.Set("Content-Type", "application/json")
		}
	}
	resp, e := c.http.Do(req)
	if e != nil {
		return nil, "", unavailable
	}
	defer resp.Body.Close()
	const limit = 2 * MiB
	b, e := io.ReadAll(io.LimitReader(resp.Body, limit+1))
	if e != nil {
		return nil, "", unavailable
	}
	status := resp.StatusCode
	if len(b) > limit {
		return nil, "", tooLarge
	}
	if status >= 300 && status < 400 {
		return nil, "", &fault{"REDIRECT_DENIED", status}
	}
	var body Map
	if !strings.HasPrefix(resp.Header.Get("Content-Type"), "application/json") || Decode(b, &body) != nil || body == nil || bytes.Contains(Canon(body), []byte(c.token)) {
		return nil, "", incompatible
	}
	if status < 200 || status >= 300 {
		code, _ := object(body["error"])["code"].(string)
		if !apiCode.MatchString(code) {
			code = "SERVICE_ERROR"
		}
		return nil, "", &fault{code, status}
	}
	tag := ""
	if etag := resp.Header.Get("ETag"); len(etag) == 66 && etag[0] == '"' && etag[65] == '"' && review.MatchString(etag[1:65]) {
		tag = etag[1:65]
	}
	return body, tag, nil
}

func object(x any) Map { v, _ := x.(Map); return v }
func selectKeys(src Map, fields string) Map {
	dest := Map{}
	for _, k := range strings.Fields(fields) {
		if v, ok := src[k]; ok {
			dest[k] = v
		}
	}
	return dest
}

func (c *connection) session() (Map, *fault) {
	if c == nil {
		return nil, &fault{"CONFIGURATION", 0}
	}
	s, _, e := c.send(request{method: "GET", path: "/session"})
	if e != nil {
		return nil, e
	}
	p := object(s["client"])
	if s["api"] != "v1" || s["owner"] != false || p["owner"] != false || p["id"] == nil || p["grants"] == nil || s["limits"] == nil {
		return nil, incompatible
	}
	out := selectKeys(s, "api profile client readers limits")
	out["clientVersion"] = Version
	out["writeEnabled"] = c.write && p["budget"] != nil
	out["payableUSD"] = 0
	out["providers"] = false
	out["directMCP"] = false
	return out, nil
}
