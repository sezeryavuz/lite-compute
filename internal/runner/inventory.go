// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"bytes"
	"context"
	"crypto/sha256"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"runtime"
	"slices"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/packaging"
	"github.com/sezeryavuz/lite-compute/workers"
	"golang.org/x/sys/cpu"
)

var errIntegrity = errors.New("runtime integrity failure")

func tree(root string) (string, error) {
	var paths []string
	e := filepath.WalkDir(root, func(path string, entry fs.DirEntry, e error) error {
		if e != nil {
			return e
		}
		if entry.IsDir() {
			return nil
		}
		rel, e := filepath.Rel(root, path)
		if e != nil || rel == "." {
			return errIntegrity
		}
		paths = append(paths, rel)
		return nil
	})
	if e != nil {
		return "", e
	}
	slices.Sort(paths)
	h := sha256.New()
	for _, rel := range paths {
		file := filepath.Join(root, rel)
		st, e := os.Lstat(file)
		if e != nil {
			return "", e
		}
		var value string
		if st.Mode()&os.ModeSymlink != 0 {
			target, e := os.Readlink(file)
			if e != nil || strings.Contains(target, "/") || target == "." || target == ".." {
				return "", errIntegrity
			}
			value = "L" + target
		} else if st.Mode().IsRegular() {
			f, e := os.Open(file)
			if e != nil {
				return "", e
			}
			sum, _, e := Hash(f)
			if f.Close() != nil || e != nil {
				return "", errIntegrity
			}
			value = "F" + sum
		} else {
			return "", errIntegrity
		}
		fmt.Fprintf(h, "%s%c%s\n", filepath.ToSlash(rel), 0, value)
	}
	return fmt.Sprintf("%x", h.Sum(nil)), nil
}

func (e Engine) verifyWorkers() (string, error) {
	dir := filepath.Join(e.Runtime, "workers")
	st, err := os.Lstat(dir)
	if err != nil || !st.IsDir() {
		return "", errIntegrity
	}
	files, err := os.ReadDir(dir)
	if err != nil {
		return "", err
	}
	known, err := workers.Files.ReadDir(".")
	if err != nil || len(files) != len(known) {
		return "", errIntegrity
	}
	hashes := map[string]string{}
	for _, f := range files {
		if !f.Type().IsRegular() {
			return "", errIntegrity
		}
		expected, err := workers.Files.ReadFile(f.Name())
		if err != nil {
			return "", errIntegrity
		}
		location := filepath.Join(dir, f.Name())
		st, err := os.Lstat(location)
		if err != nil || !st.Mode().IsRegular() || st.Size() != int64(len(expected)) {
			return "", errIntegrity
		}
		actual, err := os.ReadFile(location)
		if err != nil || !bytes.Equal(expected, actual) {
			return "", errIntegrity
		}
		hashes[f.Name()] = Sum(actual)
	}
	return Digest(hashes), nil
}

func (e Engine) Inventory() (Map, error) {
	var manifest map[string]string
	if Decode(packaging.Trees, &manifest) != nil {
		return nil, errIntegrity
	}
	lock, err := os.ReadFile(filepath.Join(e.Runtime, "runtime.lock.json"))
	if err != nil || !bytes.Equal(lock, packaging.Lock) {
		return nil, errIntegrity
	}
	hash, err := tree(filepath.Join(e.Runtime, "python"))
	if err != nil || hash != manifest[runtime.GOOS+"-"+runtime.GOARCH] {
		return nil, errIntegrity
	}
	worker, err := e.verifyWorkers()
	if err != nil {
		return nil, err
	}
	blas := "OpenBLAS"
	if runtime.GOOS == "darwin" {
		blas = "Accelerate"
	}
	features := Map{"avx2": cpu.X86.HasAVX2, "avx512f": cpu.X86.HasAVX512F, "fma": cpu.X86.HasFMA, "asimd": cpu.ARM64.HasASIMD, "sve": cpu.ARM64.HasSVE}
	return Map{"worker": worker, "runtime": hash, "lock": Sum(lock), "python": "3.13.18", "numpy": "2.5.0",
		"scipy": "1.18.0", "duckdb": "2.0.1", "blas": blas, "lapack": blas, "float": "binary64", "cpu": features,
		"threadLimits": Map{"blas": 1, "duckdb": 1, "omp": 1}}, nil
}

func (e Engine) ProbeRuntime(root string, limits Limits) error {
	if !e.Columnar() {
		return nil
	}
	for _, step := range []string{"probe", "stats-probe"} {
		if step == "stats-probe" && !e.Statistics() {
			continue
		}
		scratch, err := os.MkdirTemp(root, "lc-probe-")
		if err != nil {
			return errIntegrity
		}
		r := e.Run(context.Background(), Request{Action: step, Schema: Schema{Format: "csv"}, Limits: limits}, "", "", scratch)
		if err = os.RemoveAll(scratch); err != nil {
			return errors.New("cannot remove probe directory")
		}
		if r.Error != nil {
			return fmt.Errorf("worker isolation or resource check failed at %s", step)
		}
	}
	return nil
}
