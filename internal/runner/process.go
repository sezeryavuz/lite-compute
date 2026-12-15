// SPDX-License-Identifier: Apache-2.0
// Package runner owns bounded worker IPC. No worker inherits server configuration.
package runner

import (
	"bufio"
	"bytes"
	"context"
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"runtime/debug"
	"strconv"
	"time"

	"github.com/sezeryavuz/lite-compute/internal/exact"
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/internal/verification"
	"golang.org/x/sys/unix"
)

func NoCore() error { return unix.Setrlimit(unix.RLIMIT_CORE, &unix.Rlimit{}) }

func ExactChild() int {
	debug.SetMaxThreads(24)
	debug.SetMemoryLimit(240 * MiB)
	debug.SetTraceback("none")
	for resource, n := range map[int]uint64{unix.RLIMIT_CPU: 30, unix.RLIMIT_FSIZE: 64 * MiB, unix.RLIMIT_NOFILE: 32} {
		if unix.Setrlimit(resource, &unix.Rlimit{Cur: n, Max: n}) != nil {
			return 70
		}
	}
	if NoCore() != nil || !attached() || isolate() != nil {
		return 71
	}
	var q Request
	b, e := io.ReadAll(io.LimitReader(os.Stdin, 2*MiB))
	if e != nil || Decode(b, &q) != nil {
		return 72
	}
	if q.Action == "probe" {
		// Exercise the runtime timer path inside confinement even on a tiny
		// installation check that never triggers heap scavenging.
		if runtime.GOOS == "linux" {
			<-time.After(time.Millisecond)
		}
		_, e = os.Stdout.Write([]byte("{}"))
		if e != nil {
			return 73
		}
		return 0
	}
	if q.Action == "records" {
		o := exact.RecordsPage(q, os.NewFile(3, "source"))
		if _, e := os.Stdout.Write(Canon(o)); e != nil {
			return 75
		}
		return 0
	}
	if q.Action == "inspect" {
		o := exact.Inspect(os.NewFile(3, "source"), q.Limits)
		if _, e := os.Stdout.Write(Canon(o)); e != nil {
			return 75
		}
		return 0
	}
	if q.Action == "compare-diagnostics" {
		r, e := verification.Rows(os.NewFile(3, "reference"), os.NewFile(4, "observed"), q.Limits.Rows, q.Recipe)
		if e != nil {
			return 74
		}
		_, e = os.Stdout.Write(Canon(Output{Comparison: Map{"changed": r.Changed, "failed": r.Failed, "sample": r.Sample}}))
		if e != nil {
			return 75
		}
		return 0
	}
	if q.Action == "compare" {
		o := exact.Compare(q, os.NewFile(3, "before"), os.NewFile(4, "after"))
		if _, e := os.Stdout.Write(Canon(o)); e != nil {
			return 75
		}
		return 0
	}
	detail := bufio.NewWriterSize(os.NewFile(4, "detail"), 64*1024)
	o := exact.Execute(q, os.NewFile(3, "source"), detail)
	if detail.Flush() != nil {
		return 74
	}
	if _, e := os.Stdout.Write(Canon(o)); e != nil {
		return 75
	}
	return 0
}

const maxWorkerOutput = 4 * MiB

type capped struct{ bytes.Buffer }

func (c *capped) Write(p []byte) (int, error) {
	if c.Len()+len(p) > maxWorkerOutput {
		return 0, errors.New("worker output too large")
	}
	return c.Buffer.Write(p)
}

type Engine struct {
	Components Components
	Binary     string
	Runtime    string
}

func (e Engine) Probe() error {
	o := e.Run(context.Background(), Request{Action: "probe", Schema: Schema{Format: "csv@1.0.0"}, Limits: Profiles["laptop"]}, "", "", "")
	if o.Error != nil {
		return o.Error
	}
	return nil
}
func (e Engine) Run(ctx context.Context, q Request, source, right, scratch string) Output {
	if f := e.checkStage(q); f != nil {
		return Output{Error: f}
	}
	failure := func(code string) Output {
		return Output{Error: Fail(code, "Check isolation, runtime integrity and resource limits.")}
	}
	isExact := q.Schema.Format == "csv@1.0.0" || q.Action == "compare-diagnostics"
	budget := q.Limits.WorkerBudget(isExact)
	ctx, cancel := context.WithTimeout(ctx, time.Duration(budget.DeadlineSeconds)*time.Second)
	defer cancel()
	var cmd *exec.Cmd
	capBytes := int64(budget.MemoryMiB) * MiB
	if isExact {
		cmd = exec.CommandContext(ctx, e.Binary, "exact-child")
		if q.Action != "probe" {
			in, err := os.Open(source)
			if err != nil {
				return failure("SOURCE_UNAVAILABLE")
			}
			defer in.Close()
			var out *os.File
			if q.Action == "compare-diagnostics" || q.Action == "compare" {
				out, err = os.Open(right)
			} else {
				out, err = os.OpenFile(filepath.Join(scratch, "detail"), os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
			}
			if err != nil {
				return failure("SCRATCH")
			}
			defer out.Close()
			cmd.ExtraFiles = []*os.File{in, out}
		}
	} else {
		if _, e := e.verifyWorkers(); e != nil {
			return failure("WORKER_UNAVAILABLE")
		}
		cmd = exec.CommandContext(ctx, filepath.Join(e.Runtime, "python/bin/python3"), "-I", "-B", filepath.Join(e.Runtime, "workers/main.py"), source, right, q.Action, q.Limits.Profile)
	}
	// A confined coordinator cannot open /dev/null for writing. Drain a
	// private pipe instead, including during the first isolation probe.
	cmd.Stderr = io.Discard
	cmd.Dir = scratch
	cmd.Env = []string{"TZ=UTC", "LANG=C", "LC_ALL=C", "GOMAXPROCS=1", "GOTRACEBACK=none", "OPENBLAS_NUM_THREADS=1", "OMP_NUM_THREADS=1", "VECLIB_MAXIMUM_THREADS=1", "MKL_NUM_THREADS=1", "HOME=/nonexistent", "TMPDIR=" + scratch}
	cmd.Env = append(cmd.Env, "LC_SCRATCH_BYTES="+strconv.FormatInt(budget.ScratchBytes, 10), "LC_BUFFER_MIB="+strconv.Itoa(budget.BufferMiB))
	check := func() string {
		if q.Action == "probe" || q.Action == "stats-probe" {
			return ""
		}
		return workspaceFault(scratch, q.Limits)
	}
	if f := check(); f != "" {
		return failure(f)
	}
	// Enable a diagnostic report only during the actual Linux calculation.
	// No handler for the solver selection override is provided.
	var targets blasTrace
	if q.Action == "stats" && !isExact && runtime.GOOS == "linux" {
		cmd.Env = append(cmd.Env, "OPENBLAS_VERBOSE=2")
		targets.arch = runtime.GOARCH
		cmd.Stderr = &targets
	}
	cmd.Stdin = bytes.NewReader(Canon(q))
	var buf capped
	cmd.Stdout = &buf
	finish, err := supervise(cmd)
	if err != nil {
		return failure("WORKER_UNAVAILABLE")
	}
	defer finish()
	if err := cmd.Start(); err != nil {
		return failure("WORKER_UNAVAILABLE")
	}
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	tick := time.NewTicker(20 * time.Millisecond)
	defer tick.Stop()
	for {
		select {
		case err := <-done:
			var observed []string
			if cmd.Stderr == &targets {
				observed = targets.observation()
			}
			if ctx.Err() != nil {
				return failure("INTERRUPTED")
			}
			if f := check(); f != "" {
				return failure(f)
			}
			if err != nil {
				return failure("WORKER_FAILED")
			}
			var o Output
			if !decodeWorker(q, buf.Bytes(), &o) {
				return failure("INVALID_WORKER_RESULT")
			}
			if o.Error != nil {
				return o
			}
			o.BLASTargets = observed
			identify(q, o.Table)
			if q.Action == "run" && q.Schema.Format != "csv@1.0.0" {
				q.Action = "stats"
				return e.Run(ctx, q, "", "", scratch)
			}
			return o
		case <-tick.C:
			f := check()
			if rss(cmd.Process.Pid) > capBytes {
				f = "RESOURCE_LIMIT"
			}
			if f != "" {
				cancel()
				<-done
				return failure(f)
			}
		}
	}
}
func Size(dir string) int64 {
	var n int64
	_ = filepath.WalkDir(dir, func(path string, d os.DirEntry, err error) error {
		if err == nil && !d.IsDir() {
			if info, e := d.Info(); e == nil {
				n += info.Size()
			}
		}
		return nil
	})
	return n
}
