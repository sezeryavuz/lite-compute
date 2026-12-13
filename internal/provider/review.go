// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"strings"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Compact, session-only commitments. They cannot reconstruct a query,
// provider response or original file. The confirmation itself is one-use.
type intent struct {
	actor, generation, digest, search string
	expires                           time.Time
}
type searchState struct {
	actor, query string
	next         int
}
type recordKey struct{ actor, record string }
type recordReview struct {
	search string
	files  map[string]bool
}

func queryID(a Action) string {
	return Digest([]any{strings.Fields(a.Term), a.Size})
}
func pledge(doi, metadata string, file *File) string {
	return Digest([]any{doi, metadata, file})
}

// A new client can share only the owner's currently enabled anonymous
// connection. No credential or reconnection authority crosses this boundary.
func (p *Manager) Delegation(owner string) string {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.expire()
	if owner == "" || p.current.id != owner || len(p.current.key) != 0 || p.eligible("search", p.now()) != nil {
		return ""
	}
	return p.current.generation
}
func (p *Manager) permits(id, epoch, op string) bool {
	if id == "" || p.current.id == "" {
		return false
	}
	if epoch == "" {
		return p.current.id == id
	}
	return p.current.generation == epoch && p.current.id != id && len(p.current.key) == 0 && (op == "search" || op == "lookup" || op == "file")
}

// Lookup and preflight from a search consume the original allowance,
// including when a client omits the search ID on a previously seen record.
func (p *Manager) link(id string, a Action) (string, *Fault) {
	bad := Fail("SEARCH", "Review the result in this session with its original search and page size.")
	switch a.Op {
	case "search":
		if a.Page == 1 {
			if a.Search != "" {
				return "", bad
			}
			return "", nil
		}
		s, known := p.searches[a.Search]
		if !known || s.actor != id || s.next != a.Page || s.query != queryID(a) {
			return "", bad
		}
	case "lookup", "file":
		r, known := p.records[recordKey{id, a.Record}]
		if a.Search != "" && (!known || r.search != a.Search) {
			return "", bad
		}
		if a.Op == "file" && (!known || !r.files[pledge(a.DOI, a.Metadata, a.File)]) {
			return "", Fail("SOURCE_CHANGED", "Select a file from a current record review.")
		}
		return r.search, nil
	}
	return a.Search, nil
}

func (p *Manager) recordReview(id string, a Action, out Map) {
	add := func(r Record) {
		files := map[string]bool{}
		for i := range r.Files {
			files[pledge(r.DOI, r.Digest, &r.Files[i])] = true
		}
		p.records[recordKey{id, r.ID}] = recordReview{a.Search, files}
	}
	if a.Op == "search" {
		hits, _ := out["results"].([]Record)
		next, _ := out["nextPage"].(int)
		p.searches[a.Search] = searchState{id, queryID(a), next}
		for _, r := range hits {
			add(r)
		}
	} else if a.Op == "lookup" {
		if r, ok := out["record"].(Record); ok {
			add(r)
		}
	}
}

// A bearer can see the remaining common allowance but no other actor's
// activity, credential status, preferences, limits file or last errors.
func ClientBudget(status Map) Map {
	return Map{"localRemaining": status["localRemaining"], "providerRemaining": status["providerRemaining"],
		"payable": 0, "currency": "USD", "earliestMs": status["earliestMs"]}
}

func (p *Manager) Linked(epoch string) bool {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.expire()
	return epoch != "" && p.current.generation == epoch && len(p.current.key) == 0
}
