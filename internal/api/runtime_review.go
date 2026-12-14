// SPDX-License-Identifier: Apache-2.0
package api

import (
	"maps"

	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/internal/runner"
)

// Each job owns its observations. Do not cache a worker's choice on the service.
func observedEnvironment(base Map, targets []string) Map {
	if targets == nil {
		return base
	}
	env := maps.Clone(base)
	values := make([]any, len(targets))
	for i, name := range targets {
		values[i] = name
	}
	env["blasTargets"] = values
	return env
}

func mayReportTargets(env Map, format string) bool {
	lib, _ := env["runtime"].(Map)
	return format != "csv@1.0.0" && env["os"] == "linux" && lib["blas"] == "OpenBLAS" && lib["lapack"] == "OpenBLAS"
}

// The field is absent on earlier builds. An empty list records a Linux
// statistical worker without two independently recognizable announcements.
func validTargets(env Map, format string) bool {
	raw, present := env["blasTargets"]
	if !present {
		return true
	}
	names, ok := raw.([]any)
	if !mayReportTargets(env, format) || !ok || names == nil || len(names) != 0 && len(names) != 2 {
		return false
	}
	arch, _ := env["arch"].(string)
	if arch != "amd64" && arch != "arm64" {
		return false
	}
	for _, value := range names {
		if name, ok := value.(string); !ok || !runner.BLASName(name, arch) {
			return false
		}
	}
	return true
}

// Only static settings are known before replay. The complete environment
// digest, including the worker reports, remains mandatory in verify().
func reviewEnvironment(installed, reference Map, format string, preview Map) Map {
	known := reference
	if mayReportTargets(installed, format) {
		preview["blasPending"] = true
		known = maps.Clone(reference)
		delete(known, "blasTargets")
	}
	preview["environmentChanged"] = Digest(known) != Digest(installed)
	return preview
}
