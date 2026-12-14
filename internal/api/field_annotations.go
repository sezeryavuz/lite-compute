// SPDX-License-Identifier: Apache-2.0
package api

import . "github.com/sezeryavuz/lite-compute/internal/model"

const annotationRule = "field-annotations@1"

// Direct copies inherit an observation's source annotations. A calculated
// value can have several inputs, including unevaluated branches of an if.
func needsAnnotations(step Map) bool {
	switch step["op"] {
	case "cast":
		return step["type"] == "timestamp"
	case "derive":
		expr, _ := step["expr"].(Map)
		if len(expr) != 1 {
			return false
		}
		if seq, packed := expr["prefix"].([]any); packed && len(seq) == 1 {
			expr, _ = seq[0].(Map)
		}
		key, _ := expr["column"].(string)
		return len(expr) == 1 && key != ""
	}
	return false
}

func pinAnnotations(step Map) *Fault {
	rule, present := step["annotationRule"]
	if needsAnnotations(step) {
		if present && rule != annotationRule {
			return annotationReview()
		}
		step["annotationRule"] = annotationRule
	} else if present {
		return Fail("ANNOTATION_REVIEW", "Only direct copies and timestamp conversions accept a field annotation rule.")
	}
	return nil
}

// A typed value alone cannot reveal whether a null was a failed
// measurement or which local offset produced a UTC instant. Inspect
// both branches, even if the original field was later projected away.
func (g graph) reviewAnnotations() bool {
	for _, n := range g {
		steps, _ := n.Transform["steps"].([]any)
		for _, raw := range steps {
			step, _ := raw.(Map)
			rule, present := step["annotationRule"]
			if needsAnnotations(step) != present || present && rule != annotationRule {
				return true
			}
		}
	}
	return false
}

func annotationReview() *Fault {
	return Fail("ANNOTATION_REVIEW", "A field copy or timestamp conversion may have lost a missing reason or source offset. Inspect the saved records and prepare a new version from the originals.")
}
