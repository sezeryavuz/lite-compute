// SPDX-License-Identifier: Apache-2.0
package runner

import . "github.com/sezeryavuz/lite-compute/internal/model"

// Levels include the dependencies of each execution stage.
// The standard installation starts with all three stages available.
type Components uint8

const (
	AllComponents Components = iota
	Core
	Columnar
)

func (e Engine) Statistics() bool { return e.Components == AllComponents }
func (e Engine) Columnar() bool   { return e.Statistics() || e.Components == Columnar }

func (e Engine) CheckReader(format string) *Fault {
	if !KnownReader(format) || (format != "csv@1.0.0" && !e.Columnar()) {
		return Fail("READER", "This reader is unavailable. Check the operator's component selection.")
	}
	return nil
}

// Check before opening any source, scratch descriptor or runtime file. The
// coordinator also checks before accepting work, including recovered jobs.
func (e Engine) checkStage(q Request) *Fault {
	if q.Action != "compare-diagnostics" {
		if f := e.CheckReader(q.Schema.Format); f != nil {
			return f
		}
	}
	switch q.Action {
	case "probe", "validate", "inspect", "compare", "records":
		return nil
	case "transform":
		if e.Columnar() && q.Schema.Format != "csv@1.0.0" {
			return nil
		}
	case "run", "preview":
		if q.Schema.Format == "csv@1.0.0" || e.Statistics() {
			// Repeat admission for queued work recovered after an upgrade.
			return CheckThresholds(q.Schema, q.Recipe)
		}
	case "stats", "stats-probe", "compare-diagnostics":
		if e.Statistics() {
			return nil
		}
	}
	return Fail("COMPONENT", "This processing stage is unavailable.")
}
