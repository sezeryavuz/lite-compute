// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"maps"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/packaging"
	"github.com/sezeryavuz/lite-compute/workers"
)

// A method ID selects a public contract. An implementation ID pins the
// reviewed source bytes for an individual stage across host architectures.
// Inventory independently verifies the complete worker tree and platform.
func sourceID(names string) string {
	files := Map{"runtime.lock.json": Sum(packaging.Lock)}
	for _, part := range strings.Fields(names) {
		name := part + ".py"
		data, err := workers.Files.ReadFile(name)
		if err != nil {
			panic("missing embedded stage")
		}
		files[name] = Sum(data)
	}
	return Digest(files)
}

const readerSources = "common main parquet_guard precision readers units data_worker"

var revisions = Map{
	"parser":    sourceID(readerSources + " inspection"),
	"transform": sourceID(readerSources + " expressions grouping provenance reductions transforms"),
	"analysis":  sourceID("centering common data_worker discrete inference linear main normal_cutoff options population precision readers reductions row_io scaled statistics_worker student tails tallies units"),
}

func Implementations() Map { return maps.Clone(revisions) }

func identify(q Request, t *Table) {
	if t == nil || q.Schema.Format == "csv@1.0.0" {
		return
	}
	if t.Quality == nil {
		t.Quality = Map{}
	}
	switch q.Action {
	case "validate":
		t.Quality["implementation"] = revisions["parser"]
	case "transform":
		t.Quality["implementation"] = revisions["transform"]
		history, _ := t.Quality["history"].([]any)
		for _, x := range history {
			if a, ok := x.(Map); ok && a != nil {
				a["implementation"] = revisions["transform"]
			}
		}
	}
}
