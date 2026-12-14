// SPDX-License-Identifier: Apache-2.0
package main

import (
	"errors"
	"flag"
	"slices"
	"strings"

	"github.com/sezeryavuz/lite-compute/internal/api"
	"github.com/sezeryavuz/lite-compute/internal/runner"
)

// A repeated flag cannot replace a more restrictive list. Omission chooses
// the complete verified set. Supplying an empty list is an error.
type selection struct {
	components, methods, disabled []string
}

func once(values *[]string, known []string) func(string) error {
	return func(arg string) error {
		if *values != nil {
			return errors.New("specify each list once")
		}
		list := strings.Split(arg, ",")
		var seen []string
		for _, item := range list {
			if !slices.Contains(known, item) || slices.Contains(seen, item) {
				return errors.New("unknown or repeated entry")
			}
			seen = append(seen, item)
		}
		*values = list
		return nil
	}
}

func (p *selection) bind(fs *flag.FlagSet) {
	fs.Func("components", "enabled components (core,columnar,statistics)", once(&p.components, []string{"core", "columnar", "statistics"}))
	fs.Func("methods", "enabled versioned method IDs, separated by commas", once(&p.methods, api.MethodInventory()))
	fs.Func("disable", "disabled versioned method IDs, separated by commas", once(&p.disabled, api.MethodInventory()))
}

func (p selection) apply(e *runner.Engine) ([]string, error) {
	if p.methods != nil && p.disabled != nil {
		return nil, errors.New("choose one of --methods and --disable")
	}
	if p.components != nil {
		if !slices.Contains(p.components, "core") {
			return nil, errors.New("core is required")
		}
		switch {
		case !slices.Contains(p.components, "columnar"):
			if slices.Contains(p.components, "statistics") {
				return nil, errors.New("statistics requires columnar")
			}
			e.Components = runner.Core
		case !slices.Contains(p.components, "statistics"):
			e.Components = runner.Columnar
		}
	}
	if p.methods == nil {
		return p.disabled, nil
	}
	for _, id := range p.methods {
		if !api.Eligible(*e, id) {
			return nil, errors.New("listed method is withheld or requires another component")
		}
	}
	var excluded []string
	for _, id := range api.MethodInventory() {
		if !slices.Contains(p.methods, id) {
			excluded = append(excluded, id)
		}
	}
	return excluded, nil
}
