// SPDX-License-Identifier: Apache-2.0
package api

import (
	"maps"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func operands(op string) int {
	switch op {
	case "abs", "sqrt", "log", "exp", "pow", "isNull", "notNull":
		return 1
	case "add", "sub", "mul", "div", "lt", "le", "eq", "gt", "ge", "ne", "and", "or":
		return 2
	case "if":
		return 3
	}
	return -1
}

// Check shape before scheduling. For deep trees, use preorder nodes to
// keep even the complete replay envelope below the JSON depth ceiling.
// These nodes have no addresses, jumps, reusable values or free-form code.
func packExpression(step Map) (int, *Fault) {
	invalid := Fail("RECIPE", "Use a typed expression with exactly the operands required by each operation.")
	limit := Fail("EXPRESSION_LIMIT", "Use at most 64 nodes with a maximum depth of eight, including leaves.")
	expr, ok := step["expr"].(Map)
	if !ok {
		return 0, invalid
	}
	flat, supplied := expr["prefix"]
	var ordered []any
	if supplied {
		ordered, ok = flat.([]any)
		if !ok || len(expr) != 1 || len(ordered) == 0 {
			return 0, invalid
		}
		if len(ordered) > 64 {
			return 0, limit
		}
	}
	maxDepth, count := 0, 0
	var visit func(any, int) *Fault
	visit = func(raw any, depth int) *Fault {
		if depth > 8 || count >= 64 {
			return limit
		}
		if supplied {
			if count >= len(ordered) {
				return invalid
			}
			raw = ordered[count]
		}
		node, ok := raw.(Map)
		if !ok {
			return invalid
		}
		maxDepth = max(maxDepth, depth)
		count++
		args, hasArgs := node["args"]
		if supplied && hasArgs {
			return invalid
		}
		if !supplied {
			entry := maps.Clone(node)
			delete(entry, "args")
			ordered = append(ordered, entry)
		}
		if _, isColumn := node["column"]; isColumn {
			if len(node) != 1 {
				return invalid
			}
			return nil
		}
		if _, literal := node["literal"]; literal {
			if hasArgs || node["op"] != nil {
				return invalid
			}
			return nil
		}
		op, _ := node["op"].(string)
		n := operands(op)
		if n < 1 {
			return invalid
		}
		children, ok := args.([]any)
		if !supplied && (!ok || len(children) != n) {
			return invalid
		}
		for i := range n {
			var value any
			if !supplied {
				value = children[i]
			}
			if f := visit(value, depth+1); f != nil {
				return f
			}
		}
		return nil
	}
	if f := visit(expr, 1); f != nil {
		return 0, f
	}
	if count != len(ordered) {
		return 0, invalid
	}
	if maxDepth >= 5 {
		step["expr"] = Map{"prefix": ordered}
	}
	return count, nil
}
