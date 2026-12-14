// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"slices"
	"strings"
)

// The two libraries in the locked Linux wheels can dispatch to different
// kernels. CPU feature flags cannot establish either choice. Retain only
// constants from this list, in observation order, without guessing which
// library emitted a given line.
var x86Names = [...]string{
	"Haswell", "Katmai", "Cooperlake", "SkylakeX", "SapphireRapids", "Zen",
	"Nehalem", "Sandybridge", "Prescott", "Barcelona",
}
var armNames = [...]string{
	"ARMV8", "NeoverseN1",
	"NeoverseV1", "NeoverseV2", "CortexA57", "CortexA72", "CortexA76",
	"ThunderX2T99",
}

func blasNames(arch string) []string {
	switch arch {
	case "arm64":
		return armNames[:]
	case "amd64":
		return x86Names[:]
	}
	return nil
}

// BLASName checks both the canonical spelling and the processor family.
func BLASName(name, arch string) bool {
	return slices.Contains(blasNames(arch), name)
}

type blasTrace struct {
	line      [40]byte
	used      int
	seen      int
	labels    [2]string
	arch      string
	discarded bool
}

// Write drains the whole stream even on malformed or excessive input.
// Nothing is forwarded to stderr, a file, a client or an error message.
func (b *blasTrace) Write(data []byte) (int, error) {
	for _, v := range data {
		if b.discarded {
			break
		}
		if b.seen == len(b.labels) || b.used == len(b.line) || v != '\n' && (v < ' ' || v > '~') {
			*b = blasTrace{discarded: true}
			break
		}
		if v != '\n' {
			b.line[b.used] = v
			b.used++
			continue
		}
		name, ok := strings.CutPrefix(string(b.line[:b.used]), "Core: ")
		clear(b.line[:])
		b.used = 0
		if ok {
			for _, known := range blasNames(b.arch) {
				if strings.EqualFold(known, name) {
					b.labels[b.seen] = known
					break
				}
			}
		}
		if b.labels[b.seen] == "" {
			*b = blasTrace{discarded: true}
			break
		}
		b.seen++
	}
	return len(data), nil
}

// Empty means the statistical worker ran without two recognizable
// announcements. Nil is reserved for a path without this observer.
func (b *blasTrace) observation() []string {
	defer func() { *b = blasTrace{} }()
	if b.discarded || b.used != 0 || b.seen != len(b.labels) {
		return []string{}
	}
	return []string{b.labels[0], b.labels[1]}
}
