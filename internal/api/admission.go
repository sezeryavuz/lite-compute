// SPDX-License-Identifier: Apache-2.0
package api

import (
	"net/http"
	"strings"
)

// Limit concurrent request bodies and result serialization independently
// from the execution queue. Reserve separate lanes so long uploads and
// downloads cannot consume the last place for cancellation or inspection.
type requestBudget struct {
	work, control, status chan struct{}
}

func newBudget(slots int) requestBudget {
	return requestBudget{make(chan struct{}, 4*slots), make(chan struct{}, 2), make(chan struct{}, 2)}
}

func (b requestBudget) lane(method, path string) chan struct{} {
	switch {
	case method == "DELETE", strings.HasSuffix(path, "/cancel"), strings.HasSuffix(path, "/revoke"), strings.HasSuffix(path, "/disconnect"), path == "/storage/cleanup":
		return b.control
	case method == "GET" && (path == "/storage" || path == "/jobs/{id}" || path == "/session" || path == "/settings/providers"):
		return b.status
	default:
		return b.work
	}
}

func (b requestBudget) admit(w http.ResponseWriter, method, path string) func() {
	slots := b.lane(method, path)
	select {
	case slots <- struct{}{}:
		return func() { <-slots }
	default:
		w.Header().Set("Retry-After", "1")
		w.Header().Set("Connection", "close")
		send(w, busy())
		return nil
	}
}
