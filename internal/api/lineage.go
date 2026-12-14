// SPDX-License-Identifier: Apache-2.0
package api

import (
	"context"
	"maps"
	"os"
	"path/filepath"
	"strconv"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/internal/runner"
)

// Nodes are in dependency order. A correction's previous edition documents
// history but is not an input to the new computation.
type node struct {
	Version
	parents []int
}
type graph []node

func (g graph) checkLimits(l Limits) *Fault {
	if f := g.review().fault(); f != nil {
		return f
	}
	for _, n := range g {
		if f := n.CheckLimits(l); f != nil {
			return f
		}
	}
	return nil
}

func (s *Service) lineage(p Principal, id string) (graph, error) {
	if !s.allowed(p, id) {
		return nil, ErrInvisible
	}
	var g graph
	index := map[string]int{}
	var visit func(string) (int, error)
	visit = func(key string) (int, error) {
		if i, seen := index[key]; seen {
			if i < 0 {
				return 0, ErrStorage
			}
			return i, nil
		}
		if len(index) >= 64 {
			return 0, ErrStorage
		}
		index[key] = -1
		var n node
		if Get(s.store.DB, key, "version", &n.Version) != nil || n.ID != key || !p.sees(n.Dataset) {
			return 0, ErrInvisible
		}
		if len(n.Inputs) > 2 || (len(n.Inputs) == 0) != (n.Raw.ID != "") || (len(n.Inputs) > 0) != (n.Transform != nil) {
			return 0, ErrStorage
		}
		// Preserve implementation identity, source provenance and the measured
		// work for replay. Samples and individual column reports stay on disk.
		n.Table.Sample = nil
		n.Table.Quality = Map{"implementation": n.pinned(), "evaluations": n.Table.Quality["evaluations"], "decoded": n.Table.Quality["decoded"]}
		for _, parent := range n.Inputs {
			i, e := visit(parent)
			if e != nil {
				return 0, e
			}
			n.parents = append(n.parents, i)
		}
		i := len(g)
		index[key] = i
		g = append(g, n)
		return i, nil
	}
	_, e := visit(id)
	return g, e
}

func columnsOf(s Schema) (shape, units, categories, nulls []any) {
	for _, c := range s.Columns {
		shape = append(shape, []any{c.ID, c.Name, c.Type, c.Format, c.Scale})
		units = append(units, c.Unit)
		categories = append(categories, []any{c.Levels, c.Reference})
		if len(c.NullReasons) > 0 {
			nulls = append(nulls, []any{c.Nulls, c.NullReasons})
		} else {
			nulls = append(nulls, c.Nulls)
		}
	}
	return
}

func (n node) stage() string {
	if n.Table.Schema.Format == "csv@1.0.0" {
		return ""
	}
	if n.Raw.ID == "" {
		return "transform"
	}
	return "parser"
}

func (n node) pinned() string {
	pin, _ := n.Table.Quality["implementation"].(string)
	return pin
}

// Successful rebuilds of older tables run the installed reader. Keep
// the original version and its recorded interpretation intact.
func (g graph) environment(base Map, replay bool) Map {
	if replay {
		current, _ := base["implementations"].(Map)
		for _, n := range g {
			if name := n.stage(); name != "" && current[name] != n.pinned() {
				env := maps.Clone(base)
				env["recomputedInputs"] = true
				return env
			}
		}
	}
	return base
}

func (g graph) fingerprint(h map[string]string, r, env Map) {
	active, _ := env["implementations"].(Map)
	var raws, typed []string
	var readers, shapes, units, levels, missing, steps []any
	for _, n := range g {
		s := n.Table.Schema
		pin := n.pinned()
		if env["recomputedInputs"] == true && n.stage() != "" {
			pin, _ = active[n.stage()].(string)
		}
		if n.Raw.ID == "" {
			step := []any{n.parents, n.Transform, Digest(s), n.Table.Typed}
			if pin != "" {
				step = append(step, pin)
			}
			steps = append(steps, step)
			continue
		}
		shape, u, categories, nulls := columnsOf(s)
		raws = append(raws, n.Raw.SHA)
		if pin != "" {
			readers = append(readers, []string{s.Format, pin})
		} else {
			readers = append(readers, s.Format)
		}
		shapes = append(shapes, []any{shape, s.FloatReview})
		units = append(units, u)
		levels = append(levels, categories)
		missing = append(missing, []any{nulls, s.MissingKeys})
		typed = append(typed, n.Table.Typed)
	}
	h["raw"] = Digest(raws)
	h["sourceValues"] = Digest(typed)
	if len(raws) == 1 {
		h["raw"] = raws[0]
		h["sourceValues"] = typed[0]
	}
	h["parser"] = Digest(readers)
	h["schema"] = Digest(shapes)
	h["units"] = Digest(units)
	h["categories"] = Digest(levels)
	h["nulls"] = Digest(missing)
	h["transform"] = Digest(steps)
	h["typed"] = g[len(g)-1].Table.Typed
	h["recipe"] = Digest(r)
	for k, keys := range map[string][]string{
		"mapping":   {"columns", "response", "x", "y", "group", "event", "marginal"},
		"predicate": {"where"}, "missing": {"missing"}, "design": {"design"}, "contrast": {"contrast", "null", "nullUnit"},
		"formula": {"predictors", "interactions", "squares", "references"}, "method": {"method"},
		"uncertainty": {"confidence", "alternative", "family", "exploratory", "inference", "commonVariance", "fixedMargins", "symmetry", "ddof", "dependence", "hypotheses", "inputKind"},
	} {
		fields := Map{}
		for _, key := range keys {
			if v, yes := r[key]; yes {
				fields[key] = v
			}
		}
		if k == "method" && active["analysis"] != nil && g[len(g)-1].stage() != "" {
			fields["implementation"] = active["analysis"]
		}
		h[k] = Digest(fields)
	}
}

// Replay has one wall deadline and disk budget across all stages. Each worker
// sees only its input handles and its own scratch directory. Never open a
// previous materialization, even when replaying in the original library.
func (s *Service) rebuild(ctx context.Context, p Principal, g graph, dir string, limits *Limits) (string, *Fault) {
	var actual prepareCost
	paths := make([]string, len(g))
	refs := make([]int, len(g))
	for _, n := range g {
		for _, i := range n.parents {
			refs[i]++
		}
	}
	for i, n := range g {
		if ctx.Err() != nil || !s.auth.valid(p) || !s.allowed(p, n.ID) {
			return "", Fail("INTERRUPTED", "Replay stopped.")
		}
		local := filepath.Join(dir, "source-"+strconv.Itoa(i))
		if os.Mkdir(local, 0700) != nil {
			return "", Fail("SCRATCH", "Check working space.")
		}
		q := Request{Action: "validate", Schema: n.Table.Schema, Limits: *limits}
		input, right := "", ""
		var finish func()
		if n.Raw.ID != "" {
			finish = s.store.BeginSourceRead(n.Raw)
			if finish == nil {
				return "", Fail("CORRUPT", "Original bytes failed the integrity check.")
			}
			input = s.store.Path(n.Raw)
		} else {
			j := n.parents[0]
			input = paths[j]
			q.Action = "transform"
			q.Schema = g[j].Table.Schema
			q.Recipe = n.Transform
			if len(n.parents) == 2 {
				k := n.parents[1]
				right = paths[k]
				q.Right = &g[k].Table.Schema
			}
		}
		// Release one original at a time, including on an interrupted replay.
		out := func() Output {
			if finish != nil {
				defer finish()
			}
			return s.engine.Run(ctx, q, input, right, local)
		}()
		if out.Error != nil {
			return "", out.Error
		}
		t := out.Table
		if t == nil || t.Typed != n.Table.Typed || t.Rows != n.Table.Rows || Digest(t.Schema) != Digest(n.Table.Schema) {
			return "", Fail("DIFFERENT", "Rebuilt values, row order or schema differ at source "+strconv.Itoa(i+1)+".")
		}
		if q.Action == "transform" {
			if n.Membership.ID != "" {
				if !s.store.Valid(n.Membership) {
					return "", Fail("CORRUPT", "Saved preparation decisions are unavailable.")
				}
				file, err := os.Open(filepath.Join(local, "membership"))
				if err != nil {
					return "", Fail("DIFFERENT", "Rebuilt preparation decisions are missing.")
				}
				digest, count, err := Hash(file)
				file.Close()
				if err != nil || count != n.Membership.Bytes || digest != n.Membership.SHA {
					return "", Fail("DIFFERENT", "Rebuilt record decisions differ at source "+strconv.Itoa(i+1)+".")
				}
			}
			cost := reportedCost(*t)
			if cost == 0 || cost != reportedCost(n.Table) {
				return "", Fail("DIFFERENT", "The replay transformation cost differs at source "+strconv.Itoa(i+1)+".")
			}
			if f := actual.charge(cost); f != nil {
				return "", f
			}
		}
		if n.Table.Schema.Format == "csv@1.0.0" {
			return input, nil
		}
		file := filepath.Join(local, "table.parquet")
		info, e := os.Lstat(file)
		if e != nil || !info.Mode().IsRegular() || runner.Size(local) > limits.Scratch {
			return "", Fail("SCRATCH", "Rebuilt table exceeds scratch capacity.")
		}
		paths[i] = filepath.Join(dir, "input-"+strconv.Itoa(i)+".parquet")
		if os.Rename(file, paths[i]) != nil || os.RemoveAll(local) != nil {
			return "", Fail("SCRATCH", "Check working space.")
		}
		limits.Scratch -= info.Size()
		for _, parent := range n.parents {
			refs[parent]--
			if refs[parent] == 0 {
				f := paths[parent]
				st, e := os.Stat(f)
				if e != nil || os.Remove(f) != nil {
					return "", Fail("SCRATCH", "Could not release a temporary input.")
				}
				limits.Scratch += st.Size()
			}
		}
	}
	return paths[len(paths)-1], nil
}
