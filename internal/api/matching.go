// SPDX-License-Identifier: Apache-2.0
package api

import (
	"maps"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

const pivotRule = "complete-exact@2"
const joinRule = "nonblank-exact@1"

// A prior numeric, Boolean or temporal lookup never contained an empty
// string. For an older text lookup the archive has no such guarantee.
// The right-hand schema stays fixed across all steps of one operation.
func priorJoinCompatible(step Map, right Schema) bool {
	if rule, ok := step["keyRule"]; ok {
		return rule == joinRule
	}
	keys, _ := step["keys"].(Map)
	if len(keys) == 0 || len(keys) > len(right.Columns) {
		return false
	}
	possible := map[string]bool{}
	for _, c := range right.Columns {
		switch c.Type {
		case "decimal", "int64", "date", "timestamp", "bool":
			possible[c.ID] = true
		}
	}
	for _, key := range keys {
		if id, ok := key.(string); !ok || !possible[id] {
			return false
		}
	}
	return true
}

// A distinctness check within one binary64 column cannot rule out a
// collision with a separately rounded value in another file. Trace fields
// through the bounded preparation graph. A later cast does not restore bits.
type roundedFields map[string]bool

func (r roundedFields) expression(x any, floating bool) bool {
	switch n := x.(type) {
	case Map:
		if key, ok := n["column"].(string); ok {
			return r[key]
		}
		if floating {
			switch n["op"] {
			case "add", "sub", "mul", "div", "pow", "abs", "sqrt", "log", "exp":
				return true
			}
		}
		return r.expression(n["args"], floating) || r.expression(n["prefix"], floating)
	case []any:
		for _, child := range n {
			if r.expression(child, floating) {
				return true
			}
		}
	}
	return false
}

func (r roundedFields) apply(step Map, right roundedFields) bool {
	id := func(field string) string { v, _ := step[field].(string); return v }
	list := func(field string) []any { v, _ := step[field].([]any); return v }
	keep := func(field string) {
		selected := roundedFields{}
		for _, value := range list(field) {
			if k, ok := value.(string); ok && r[k] {
				selected[k] = true
			}
		}
		clear(r)
		maps.Copy(r, selected)
	}
	switch step["op"] {
	case "project":
		keep("columns")
	case "cast":
		if id("type") == "float64" {
			r[id("column")] = true
		}
	case "derive":
		if r.expression(step["expr"], step["floatReview"] == true) {
			r[id("id")] = true
		}
	case "join":
		keys, _ := step["keys"].(Map)
		for left, other := range keys {
			k, ok := other.(string)
			if !ok || r[left] || right[k] {
				return false
			}
		}
		prefix := id("prefix")
		for name := range right {
			// All matching fields must already have passed the test above.
			if len(prefix)+len(name) > 64 {
				return false
			}
			r[prefix+name] = true
		}
	case "long":
		rounded := false
		for _, value := range list("columns") {
			k, ok := value.(string)
			if !ok {
				return false
			}
			rounded = rounded || r[k]
			delete(r, k)
		}
		if rounded {
			r[id("value")] = true
		}
	case "wide":
		if step["keyRule"] != pivotRule {
			return false
		}
		rounded := r[id("value")]
		keep("keys")
		if len(r) != 0 {
			return false
		}
		if rounded {
			for _, value := range list("levels") {
				k, ok := value.(string)
				if !ok {
					return false
				}
				r[k] = true
			}
		}
	case "group":
		keep("keys")
		for _, raw := range list("aggregates") {
			a, ok := raw.(Map)
			if !ok {
				return false
			}
			if a["fn"] != "count" && a["fn"] != "missing" {
				k, _ := a["id"].(string)
				r[k] = true
			}
		}
	}
	return len(r) <= Profiles["large"].Columns
}

func (g graph) keyState() (roundedFields, bool) {
	if len(g) == 0 {
		return nil, false
	}
	states := make([]roundedFields, len(g))
	for i, n := range g {
		r := roundedFields{}
		if len(n.parents) > 0 {
			maps.Copy(r, states[n.parents[0]])
			var other roundedFields
			if len(n.parents) == 2 {
				other = states[n.parents[1]]
			}
			steps, _ := n.Transform["steps"].([]any)
			for _, raw := range steps {
				step, ok := raw.(Map)
				if !ok || step["op"] == "join" && (len(n.parents) != 2 || !priorJoinCompatible(step, g[n.parents[1]].Table.Schema)) || !r.apply(step, other) {
					return nil, false
				}
			}
		}
		for _, c := range n.Table.Schema.Columns {
			if c.Type == "float64" {
				r[c.ID] = true
			}
		}
		states[i] = r
	}
	return states[len(states)-1], true
}

func keyReview() *Fault {
	return Fail("KEY_REVIEW", "An earlier pivot or join lacks verified matching keys. Prepare a new version from the original with complete, exact keys.")
}

// Return advisories alongside historical data, never inside the stored
// records. An older matching decision remains inspectable by its owner.
type preparationReview struct {
	ReviewAnnotations bool `json:"reviewAnnotations,omitzero"`
	ReviewUnits       bool `json:"reviewUnits,omitzero"`
	ReviewKeys        bool `json:"reviewKeys,omitzero"`
	ReviewSpread      bool `json:"reviewSpread,omitzero"`
}

func (g graph) matchingHistory() (preparationReview, roundedFields) {
	rounded, ok := g.keyState()
	return preparationReview{ReviewUnits: g.checkLabels() != nil, ReviewKeys: !ok, ReviewSpread: g.reviewSpread(), ReviewAnnotations: g.reviewAnnotations()}, rounded
}

func (g graph) review() preparationReview {
	review, _ := g.matchingHistory()
	return review
}

func (h preparationReview) fault() *Fault {
	if h.ReviewUnits {
		return unitReview()
	}
	if h.ReviewKeys {
		return keyReview()
	}
	if h.ReviewSpread {
		return spreadReview()
	}
	if h.ReviewAnnotations {
		return annotationReview()
	}
	return nil
}

func (h preparationReview) annotate(m Map) {
	if h.ReviewUnits {
		m["reviewUnits"] = true
	}
	if h.ReviewKeys {
		m["reviewKeys"] = true
	}
	if h.ReviewSpread {
		m["reviewSpread"] = true
	}
	if h.ReviewAnnotations {
		m["reviewAnnotations"] = true
	}
}

func (s *Service) reviewPreparation(p Principal, version string) (preparationReview, error) {
	g, e := s.lineage(p, version)
	if e != nil {
		return preparationReview{}, e
	}
	return g.review(), nil
}

type heldVersion struct {
	Version
	preparationReview
}
type heldRun struct {
	Run
	preparationReview
	ReviewSampling bool `json:"reviewSampling,omitzero"`
	ReviewFilter   bool `json:"reviewFilter,omitzero"`
	ReviewLevels   bool `json:"reviewLevels,omitzero"`
}
