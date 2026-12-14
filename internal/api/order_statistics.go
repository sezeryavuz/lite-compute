// SPDX-License-Identifier: Apache-2.0
package api

import . "github.com/sezeryavuz/lite-compute/internal/model"

const orderRule = "type7@2"

func hasOrderStatistics(step Map) bool {
	if step["op"] != "group" {
		return false
	}
	aggregates, _ := step["aggregates"].([]any)
	for _, item := range aggregates {
		a, _ := item.(Map)
		switch a["fn"] {
		case "median", "iqr", "quantile", "mad":
			return true
		}
	}
	return false
}

// A rounded aggregate can affect a later selection even if the field has
// since been projected away. Check both sides of a multi-parent operation.
func (g graph) reviewSpread() bool {
	for _, n := range g {
		steps, _ := n.Transform["steps"].([]any)
		for _, raw := range steps {
			step, _ := raw.(Map)
			if hasOrderStatistics(step) && step["orderRule"] != orderRule {
				return true
			}
		}
	}
	return false
}

func spreadReview() *Fault {
	return Fail("SPREAD_REVIEW", "An earlier grouped calculation may have rounded before computing spread. Inspect the saved rows and prepare a new version from the original measurements.")
}
