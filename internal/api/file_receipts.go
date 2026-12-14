// SPDX-License-Identifier: Apache-2.0
package api

import (
	"slices"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/internal/provider"
)

// Source counts from one, in the same order as the numbered original
// files. Transformed inputs have no independent transfer receipt.
type fileReceipt struct {
	Source int                 `json:"source"`
	Bytes  int64               `json:"bytes"`
	SHA    string              `json:"sha256"`
	Origin provider.FileOrigin `json:"origin"`
}

func (m *manifest) addReceipt(i int, n node, rights catalog.Rights) bool {
	if n.Origin == nil {
		return true
	}
	f := fileReceipt{Source: i + 1, Bytes: n.Raw.Bytes, SHA: n.Raw.SHA}
	if n.Raw.ID == "" || len(n.parents) != 0 || Decode(Canon(n.Origin), &f.Origin) != nil ||
		!f.Origin.Consistent(rights, f.SHA, f.Bytes) {
		return false
	}
	m.FileReceipts = append(m.FileReceipts, f)
	return true
}

func (m manifest) validReceipts(sources []source) bool {
	if m.FileReceipts == nil {
		return true
	}
	if len(m.FileReceipts) == 0 || len(m.FileReceipts) > len(sources) || m.Mode == "receipt" {
		return false
	}
	previous := 0
	for _, f := range m.FileReceipts {
		if f.Source <= previous || f.Source > len(sources) {
			return false
		}
		previous = f.Source
		i := f.Source - 1
		item := sources[i]
		if len(item.Inputs) != 0 || f.SHA != item.Raw || !f.Origin.Consistent(item.Citation, f.SHA, f.Bytes) {
			return false
		}
		if m.Mode == "full" {
			wanted := part{sourceLabel(i, item.Schema), f.SHA, f.Bytes}
			if !slices.Contains(m.Parts, wanted) {
				return false
			}
		}
	}
	return true
}

// An offline copy has verified bytes but no independently observed
// provider response. Keep the sender's claim out of the local catalogue.
func (m manifest) matchesReceipts(g graph) bool {
	for _, f := range m.FileReceipts {
		n := g[f.Source-1] // inspect checked the indexes and replay matched the graph length
		if f.Bytes != n.Raw.Bytes || f.SHA != n.Raw.SHA || n.Origin != nil && Digest(f.Origin) != Digest(n.Origin) {
			return false
		}
	}
	return true
}
