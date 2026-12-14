// SPDX-License-Identifier: Apache-2.0
package api

import (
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
	if !c.decode(&spec) || !KnownReader(spec.Format) {
		return invalid()
	}
	if f := s.engine.CheckReader(spec.Format); f != nil {
		return problem(f)
	}
	if u.Raw.Bytes > s.store.Limits.Source {
		return problem(Fail("SOURCE_SIZE", "Check the current byte limit before inspecting this draft."))
	}
	if !s.queue.acquire(spec.Format, "") {
		return busy()
	}
	defer s.queue.release(spec.Format, "")
	if !s.store.Valid(u.Raw) {
		return storage()
	}
	req := Request{Action: "inspect", Schema: Schema{Format: spec.Format}}
	return s.requestWork(c, []string{u.ID}, req, s.store.Path(u.Raw), "", func(out Output, _ string) answer {
		if !s.auth.valid(c.p) || !s.allowed(c.p, u.ID) {
			return hidden()
		}
		return ok(Map{"draft": u.ID, "raw": u.Raw, "inspection": out.Inspection, "validated": false})
	})
}
