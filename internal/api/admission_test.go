// SPDX-License-Identifier: Apache-2.0
package api

import (
	"net/http/httptest"
	"testing"
)

func TestPriorityUnderLoad(t *testing.T) {
	for slots := 1; slots <= 4; slots *= 2 {
		b := newBudget(slots)
		var active []func()
		for range 4 * slots {
			release := b.admit(httptest.NewRecorder(), "POST", "/datasets/{id}/drafts")
			if release == nil {
				t.Fatal("early refusal")
			}
			active = append(active, release)
		}
		w := httptest.NewRecorder()
		if b.admit(w, "GET", "/datasets") != nil || w.Code != 429 || w.Header().Get("Retry-After") != "1" {
			t.Fatal("missing backpressure")
		}
		for _, path := range []string{"/jobs/{id}/cancel", "/drafts/{id}/validation/cancel", "/datasets/{id}/revoke", "/settings/providers/zenodo/disconnect"} {
			release := b.admit(httptest.NewRecorder(), "POST", path)
			if release == nil {
				t.Fatal("control unreachable", path)
			}
			release()
		}
		for range 2 {
			active = append(active, b.admit(httptest.NewRecorder(), "DELETE", "/session"))
		}
		for _, path := range []string{"/storage", "/jobs/{id}", "/session"} {
			release := b.admit(httptest.NewRecorder(), "GET", path)
			if release == nil {
				t.Fatal("status unreachable", path)
			}
			release()
		}
		for _, release := range active {
			if release == nil {
				t.Fatal("wrong control limit")
			}
			release()
		}
		if len(b.work)+len(b.control)+len(b.status) != 0 {
			t.Fatal("slot leak")
		}
	}
}
