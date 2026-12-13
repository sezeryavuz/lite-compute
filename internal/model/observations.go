// SPDX-License-Identifier: Apache-2.0
package model

// Requested offsets are zero-based. All scientific ordinals, field positions
// and source line numbers are one-based within an immutable version.
type Window struct {
	Offset int   `json:"offset"`
	Limit  int   `json:"limit"`
	Total  int   `json:"total"`
	Inputs []int `json:"inputs"`
	Linked bool  `json:"linked"`
}

type Membership struct {
	Step       int    `json:"step"`
	First      int    `json:"first"`
	Count      int    `json:"count"`
	KeyDigest  string `json:"keyDigest"`
	Membership string `json:"membership"`
}

type MissingCell struct {
	Column int    `json:"column"`
	Kind   string `json:"kind"`
	Reason string `json:"reason"`
}

type Observation struct {
	Missing []MissingCell     `json:"missing,omitempty"`
	Offsets map[string]string `json:"offsets,omitempty"`
	Ordinal int               `json:"ordinal"`
	Values  []any             `json:"values"`
	Clipped []int             `json:"clipped,omitempty"`
	Span    []int             `json:"span,omitempty"`
	Left    []int             `json:"left,omitempty"`
	Right   []int             `json:"right,omitempty"`
	Groups  []Membership      `json:"groups,omitempty"`
}
type Records struct {
	Items []Observation `json:"items"`
}
