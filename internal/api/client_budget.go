// SPDX-License-Identifier: Apache-2.0
package api

import (
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// These allowances exist only for the lifetime of a bearer. They cannot buy
// network access or exceed the library's admission limits.
type ClientBudget struct {
	Requests    int   `json:"requests"`
	Jobs        int   `json:"jobs"`
	UploadBytes int64 `json:"uploadBytes"`
	Recurring   bool  `json:"recurring"`
}
type ClientUsage struct {
	Requests    int   `json:"requests"`
	Jobs        int   `json:"jobs"`
	UploadBytes int64 `json:"uploadBytes"`
	LastUse     int64 `json:"lastUse"`
}

func (p Principal) bounds(body []byte) bool {
	var fields Map
	if !DecodeOptions(body, &fields, 3) || p.Usage != nil || fields["datasets"] == nil {
		return false
	}
	if _, set := fields["usage"]; set {
		return false
	}
	b := p.Budget
	if b == nil {
		return true
	}
	raw, ok := fields["budget"].(Map)
	if !ok || len(raw) != 4 || raw["recurring"] == nil || raw["requests"] == nil || raw["jobs"] == nil || raw["uploadBytes"] == nil {
		return false
	}
	return b.Requests >= 1 && b.Requests <= 1000 && b.Jobs >= 0 && b.Jobs <= 20 &&
		(b.Jobs <= 1 || b.Recurring) && (b.Jobs == 0 || p.has("run:create")) &&
		b.UploadBytes >= 0 && b.UploadBytes <= 128*MiB && (b.UploadBytes == 0 || p.has("data:write")) &&
		!p.has("provider:discover") && !p.has("provider:fetch")
}

// Count requests including retries. A second debit for an original submission
// happens after the operation-key check, before any worker, file or job starts.
// Never prevent a client from checking its allowance, stopping work or leaving.
func (a *Access) debit(p Principal, path string, original bool, length int64) bool {
	if p.Budget == nil || path == "/session" || strings.HasSuffix(path, "/cancel") {
		return true
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	for key, current := range a.sessions {
		if current.ID != p.ID || current.Expires <= Now() || current.Budget == nil || current.Usage == nil {
			continue
		}
		used := *current.Usage
		switch {
		case !original:
			used.Requests++
		case path == "/versions/{id}/jobs" || path == "/runs/{id}/replays" || path == "/replays":
			used.Jobs++
		case path == "/datasets/{id}/drafts":
			if length <= 0 || length > current.Budget.UploadBytes-used.UploadBytes {
				return false
			}
			used.UploadBytes += length
		default:
			return true
		}
		if used.Requests > current.Budget.Requests || used.Jobs > current.Budget.Jobs {
			return false
		}
		used.LastUse = Now()
		current.Usage = &used // snapshots in concurrent requests stay immutable
		a.sessions[key] = current
		return true
	}
	return false
}

func spent() answer {
	return fail(429, "CLIENT_BUDGET", "Check the current client allowance. Only the owner can authorize additional work.")
}

func (s *Service) clientSession(p Principal, reply Map) {
	reply["api"] = "v1"
	reply["client"] = p
	reply["limits"] = s.store.Limits
	if p.has("methods:read") {
		readers := []string{}
		for _, format := range []string{"csv@1.0.0", "csv", "tsv", "json", "jsonl", "parquet"} {
			if s.engine.CheckReader(format) == nil {
				readers = append(readers, format)
			}
		}
		reply["readers"] = readers
	}
}
