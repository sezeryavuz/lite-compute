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
	"syscall"

	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/packaging"
	"github.com/sezeryavuz/lite-compute/workers"
	"golang.org/x/sys/cpu"
)

var errIntegrity = errors.New("runtime integrity failure")

// Runtime content belongs to this installation. A byte-for-byte copy
// reached via a mutable alias is not an independent file.
func installationFile(st os.FileInfo) bool {
	if st == nil || !st.Mode().IsRegular() {
		return false
	}
	stat, ok := st.Sys().(*syscall.Stat_t)
	return ok && stat.Nlink == 1
}

func matchesFile(name string, expected []byte) bool {
	st, err := os.Lstat(name)
	if err != nil || !installationFile(st) || st.Size() != int64(len(expected)) {
		return false
	}
	data, err := os.ReadFile(name)
	return err == nil && bytes.Equal(data, expected)
}

func tree(root string) (string, error) {
	var paths []string
	// The pinned tree hashes leaves. Empty directories have no leaf and
	// would otherwise escape both the hash and the reviewed inventory.
	empty := make(map[string]bool)
	e := filepath.WalkDir(root, func(path string, entry fs.DirEntry, e error) error {
		if e != nil {
			return e
		}
		delete(empty, filepath.Dir(path))
		if entry.IsDir() {
			empty[path] = true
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
	if len(empty) != 0 || len(paths) == 0 {
		return "", errIntegrity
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
		} else if installationFile(st) {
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
		if !matchesFile(location, expected) {
			return "", errIntegrity
		}
		hashes[f.Name()] = Sum(expected)
	}
	return Digest(hashes), nil
}

func (e Engine) Inventory() (Map, error) {
	var manifest map[string]string
	if Decode(packaging.Trees, &manifest) != nil {
		return nil, errIntegrity
	}
	if !matchesFile(filepath.Join(e.Runtime, "runtime.lock.json"), packaging.Lock) {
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
	return Map{"worker": worker, "runtime": hash, "lock": Sum(packaging.Lock), "python": "3.13.18", "numpy": "2.5.0",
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
			return fmt.Errorf("worker isolation or resource check failed at %s. Check kernel support, local runtime storage and resource limits", step)
		}
	}
	return nil
}
