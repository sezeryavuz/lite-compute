// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"os"
	"slices"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// A reviewed local allowlist, never a service-discovered menu. An unknown
// provider quota is distinct from an unverified or chargeable price.
type profile struct {
	Version    string   `json:"version"`
	Provider   string   `json:"provider"`
	Operations []string `json:"operations"`
	Tier       string   `json:"tier"`
	Origin     string   `json:"origin"`
	Verb       string   `json:"verb"`
	Price      string   `json:"price"`
	Account    string   `json:"account"`
	Reviewed   string   `json:"reviewed"`
	Expires    string   `json:"expires"`
	Windows    Map      `json:"windows"`
	Payload    Map      `json:"payload"`
	Evidence   []string `json:"evidence"`
	Cache      string   `json:"cache"`
}

func zenodoPolicy() profile {
	return profile{
		Version: "anonymous-read@1", Provider: "zenodo", Operations: []string{"search", "lookup", "test", "file"},
		Tier: "guest", Origin: "https://zenodo.org", Verb: "GET", Account: "none", Price: "verified-free",
		Reviewed: "2026-12-13", Expires: "2027-03-13",
		Windows:  Map{"scope": "outbound IP", "day": "unknown", "reset": "server feedback plus rolling local windows", "perMinute": 60, "perHour": 2000, "searchPerMinute": 30, "localMinute": 48, "localHour": 1600, "localSearchMinute": 24, "concurrent": 1, "publishedConcurrency": "unknown"},
		Payload:  Map{"metadataBytes": MiB, "fileBytes": 128 * MiB, "costUnit": "one request plus actual file bytes", "payableCeilingUSD": 0, "dailyFileAllowance": "unknown", "publishedPageSize": 25, "localPageSize": 10},
		Evidence: []string{"https://about.zenodo.org/terms/", "https://about.zenodo.org/principles/", "https://about.zenodo.org/policies/", "https://developers.zenodo.org/#rate-limiting", "https://help.zenodo.org/docs/deposit/about-records/", "https://help.zenodo.org/docs/deposit/describe-records/licenses/"},
		Cache:    "No provider response is cached. TTL 0. No fields eligible.",
	}
}
func (r profile) authorize(op string, now time.Time) *Fault {
	start, err := time.Parse(time.DateOnly, r.Reviewed)
	expires, err2 := time.Parse(time.DateOnly, r.Expires)
	if err != nil || err2 != nil || now.Before(start) || !now.Before(expires) {
		return Fail("REVIEW_EXPIRED", "Check the route review and system clock.")
	}
	if r.Price != "verified-free" || r.Account != "none" || r.Provider != "zenodo" || r.Tier != "guest" || r.Origin != "https://zenodo.org" || r.Verb != "GET" || r.Version != "anonymous-read@1" || len(r.Evidence) == 0 || !slices.Contains(r.Operations, op) {
		return Fail("FREE_POLICY", "Verified free access for this operation is required.")
	}
	return nil
}
func (p *Manager) eligible(op string, now time.Time) *Fault {
	if !p.enabled {
		return Fail("OPERATOR_OFFLINE", "Public reads are disabled by the operator.")
	}
	if p.simulated { // Fixtures cannot speak to a network. Use the contract date for reproducible offline checks.
		now = time.Date(2026, 12, 13, 0, 0, 0, 0, time.UTC)
	}
	return p.profile.authorize(op, now)
}

// A local configuration may lower shared IP and volume allowances. Unknown
// keys and non-regular files fail closed. The operator cannot set a price,
// enable a provider or raise a guard through the preferences file.
func OperatorLimits(path string) (Allowance, *Fault) {
	if path == "" {
		return Defaults, nil
	}
	bad := Fail("LIMITS", "Check the operator provider limits file.")
	info, e := os.Lstat(path)
	if e != nil || !info.Mode().IsRegular() || info.Size() <= 0 || info.Size() > 4096 {
		return Allowance{}, bad
	}
	b, e := os.ReadFile(path)
	var fields Map
	if e != nil || Decode(b, &fields) != nil || len(fields) == 0 {
		return Allowance{}, bad
	}
	for _, v := range fields {
		if v == nil {
			return Allowance{}, bad
		}
	}
	a := Defaults
	if Decode(b, &a) != nil || !a.valid() {
		return Allowance{}, bad
	}
	return a.min(Defaults), nil
}

func (p *Manager) effective() Allowance {
	a := p.operator.min(p.requested)
	a.Cache = 0
	a.CacheHours = 0
	a.Pace = max(a.Pace, 1250)
	a.Bytes = min(a.Bytes, 128*MiB)
	return a
}
