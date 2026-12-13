// SPDX-License-Identifier: Apache-2.0
package api

import (
	"slices"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func (s *Service) draftInspection(c *call) answer {
	var u Draft
	if !s.get(c, c.id(), "draft", &u) {
		return hidden()
	}
	var spec struct {
		Format string `json:"format"`
	}
	if !c.decode(&spec) || !slices.Contains([]string{"csv@1.0.0", "csv", "tsv", "json", "jsonl", "parquet"}, spec.Format) {
		return invalid()
	}
	if !s.queue.acquire(spec.Format) {
		return busy()
	}
	defer s.queue.release(spec.Format)
	if !s.store.Valid(u.Raw) {
		return storage()
	}
	req := Request{Action: "inspect", Schema: Schema{Format: spec.Format}}
	return s.work(c.r.Context(), req, s.store.Path(u.Raw), "", func(out Output, _ string) answer {
		if !s.auth.valid(c.p) || !s.allowed(c.p, u.ID) {
			return hidden()
		}
		return ok(Map{"draft": u.ID, "raw": u.Raw, "inspection": out.Inspection, "validated": false})
	})
}
