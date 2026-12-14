// SPDX-License-Identifier: Apache-2.0
package api

import (
	"maps"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Reconstruct label use from the recipe, including across saved versions.
// Old rows and digests are evidence. Never patch them or infer the original
// measurement scale from the magnitude.
type unitUse uint8

const (
	mixedMeasure  unitUse = 1
	replacedLabel unitUse = 2
)

type labelState map[string]unitUse

func (u labelState) apply(step Map, right labelState) bool {
	id := func(name string) string { key, _ := step[name].(string); return key }
	list := func(name string) []any { values, _ := step[name].([]any); return values }
	set := func(key string, state unitUse) {
		if state == 0 {
			delete(u, key)
		} else {
			u[key] = state
		}
	}
	keep := func(field string) {
		saved := labelState{}
		for _, raw := range list(field) {
			k, _ := raw.(string)
			if state := u[k]; state != 0 {
				saved[k] = state
			}
		}
		clear(u)
		maps.Copy(u, saved)
	}
	col := id("column")
	switch step["op"] {
	case "project":
		keep("columns")
	case "cast":
		if id("unit") == "mixed" {
			set(col, mixedMeasure)
		}
	case "convert":
		label := id("unitColumn")
		delete(u, col)
		if label != "" {
			if u[label] == replacedLabel {
				return false
			}
			if step["keepUnitLabels"] != true {
				for _, state := range u {
					if state == mixedMeasure {
						return false
					}
				}
				u[label] = replacedLabel
			}
		}
	case "derive":
		// A copied or conditionally selected label is still a target label.
		if u.copiesLabel(step["expr"]) {
			set(id("id"), replacedLabel)
		}
	case "join":
		keys, _ := step["keys"].(Map)
		lookup := map[string]bool{}
		for _, value := range keys {
			name, _ := value.(string)
			lookup[name] = true
		}
		prefix := id("prefix")
		for name, state := range right {
			if !lookup[name] {
				if len(prefix)+len(name) > 64 {
					return false
				}
				set(prefix+name, state)
			}
		}
	case "long":
		var value unitUse
		for _, raw := range list("columns") {
			key, _ := raw.(string)
			if u[key] != 0 {
				value = u[key]
			}
			delete(u, key)
		}
		set(id("value"), value)
	case "wide":
		value := u[id("value")]
		keep("keys")
		for _, raw := range list("levels") {
			key, _ := raw.(string)
			set(key, value)
		}
	case "group":
		keep("keys")
	}
	return len(u) <= Profiles["large"].Columns
}

func (u labelState) copiesLabel(value any) bool {
	switch x := value.(type) {
	case Map:
		if key, ok := x["column"].(string); ok && u[key] == replacedLabel {
			return true
		}
		return u.copiesLabel(x["prefix"]) || u.copiesLabel(x["args"])
	case []any:
		for _, child := range x {
			if u.copiesLabel(child) {
				return true
			}
		}
	}
	return false
}

func (g graph) labelState() (labelState, bool) {
	states := make([]labelState, len(g))
	for i, n := range g {
		if len(n.parents) == 0 {
			state := labelState{}
			for _, c := range n.Table.Schema.Columns {
				if c.Unit == "mixed" {
					state[c.ID] = mixedMeasure
				}
			}
			states[i] = state
			continue
		}
		state := maps.Clone(states[n.parents[0]])
		var right labelState
		if len(n.parents) == 2 {
			right = states[n.parents[1]]
		}
		steps, _ := n.Transform["steps"].([]any)
		for _, raw := range steps {
			step, ok := raw.(Map)
			if !ok || !state.apply(step, right) {
				return nil, false
			}
		}
		states[i] = state
	}
	if len(states) == 0 {
		return nil, false
	}
	return states[len(states)-1], true
}

func unitReview() *Fault {
	return Fail("UNIT_REVIEW", "An earlier conversion may have replaced shared unit labels. Prepare a new version from the original measurements and retain the source labels.")
}

func (g graph) checkLabels() *Fault {
	if _, ok := g.labelState(); !ok {
		return unitReview()
	}
	return nil
}

func (s *Service) reviewUnits(p Principal, version string) (bool, error) {
	g, e := s.lineage(p, version)
	if e != nil {
		return false, e
	}
	return g.checkLabels() != nil, nil
}

// Attach an advisory only to the response. Stored versions, ETags for
// unaffected versions and the evidence inside historical runs stay intact.
type heldVersion struct {
	Version
	ReviewUnits bool `json:"reviewUnits"`
}
type heldRun struct {
	Run
	ReviewUnits bool `json:"reviewUnits"`
}
