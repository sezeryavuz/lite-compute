// SPDX-License-Identifier: Apache-2.0
package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"runtime"
	"runtime/debug"
	"strconv"
	"syscall"
	"time"

	"github.com/sezeryavuz/lite-compute/internal/api"
	"github.com/sezeryavuz/lite-compute/internal/catalog"
	"github.com/sezeryavuz/lite-compute/internal/client"
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/internal/provider"
	"github.com/sezeryavuz/lite-compute/internal/runner"
	"github.com/sezeryavuz/lite-compute/internal/verification"
)

var revision = "development"

func main() {
	if len(os.Args) == 2 && os.Args[1] == "exact-child" {
		os.Exit(runner.ExactChild())
	}
	if runner.NoCore() != nil {
		os.Exit(70)
	}
	syscall.Umask(0077)
	if len(os.Args) > 1 {
		switch os.Args[1] {
		case "tunnel":
			if len(os.Args) != 2 {
				os.Exit(2)
			}
			os.Exit(client.Tunnel())
		case "client", "mcp":
			os.Exit(client.Main(os.Args[1:]))
		case "help", "--help":
			fmt.Println("LiteCompute", revision)
			fmt.Println("Use managed on a prepared Linux host, serve --help, probe [--numerics], sqlite-info, policy, controls, migrate, backup, verify-backup or restore.")
			fmt.Println("For scoped REST clients use client --help or mcp --help. Use tunnel with a paired HTTPS host.")
			return
		}
	}
	if e := run(); e != nil {
		fmt.Fprintln(os.Stderr, e)
		os.Exit(1)
	}
}
func run() error {
	if len(os.Args) < 2 {
		return errors.New("use litecompute serve [--init] --data DIRECTORY")
	}
	switch os.Args[1] {
	case "managed", "managed-child":
		return routeManaged()
	case "serve":
		return start(os.Args[2:], nil)
	}
	database, e := catalog.VerifySQLite()
	if e != nil {
		return e
	}
	switch os.Args[1] {
	case "sqlite-info":
		if len(os.Args) != 2 {
			return errors.New("sqlite-info takes no arguments")
		}
		_, e := fmt.Print(database.Text())
		return e
	case "policy":
		return policy(os.Args[2:])
	case "backup", "controls", "restore", "verify-backup", "migrate":
		return maintenance(os.Args[1], os.Args[2:])
	}
	binary, e := os.Executable()
	if e != nil {
		return errors.New("executable unavailable")
	}
	engine := runner.Engine{Binary: binary, Runtime: filepath.Dir(binary)}
	if os.Args[1] == "probe" {
		numerics := len(os.Args) == 3 && os.Args[2] == "--numerics"
		if len(os.Args) != 2 && !numerics {
			return errors.New("use litecompute probe [--numerics]")
		}
		if engine.Probe() != nil {
			return errors.New("exact isolation unavailable")
		}
		if _, e = engine.Inventory(); e != nil {
			return errors.New("runtime integrity unavailable")
		}
		if e = engine.ProbeRuntime("", Profiles["small"]); e != nil || !numerics {
			return e
		}
		if e = engine.CheckInstallation(); e != nil {
			return e
		}
		_, e = fmt.Println("Synthetic Welch check passed. Seven observations gave B minus A = 2 mg/L and df = 5.")
		return e
	}
	return errors.New("unknown command")
}

func start(args []string, m *managed) error {
	database, e := catalog.VerifySQLite()
	if e != nil {
		return e
	}
	binary, e := os.Executable()
	if e != nil {
		return errors.New("binary unavailable")
	}
	engine := runner.Engine{Binary: binary, Runtime: filepath.Dir(binary)}
	fs := flag.NewFlagSet("serve", flag.ContinueOnError)
	root := fs.String("data", "data", "private library directory")
	init := fs.Bool("init", false, "create a new library")
	profile := fs.String("profile", "", "laptop, small or large")
	port := fs.Int("port", 8761, "loopback port, or zero for a free port")
	var choices selection
	choices.bind(fs)
	providerFile := fs.String("provider-limits", "", "non-secret JSON limits for public reads")
	live := fs.Bool("zenodo", false, "permit separately confirmed public Zenodo operations")
	sim := fs.Bool("simulate-providers", false, "synthetic in-process provider only")
	hosted := fs.Bool("hosted", false, "hosted mode with a mounted volume and authenticated gateway")
	if e := fs.Parse(args); e != nil || fs.NArg() != 0 {
		return errors.New("invalid arguments")
	}
	if *live && *sim {
		return errors.New("choose zero or one provider mode")
	}
	providerLimits, failure := provider.OperatorLimits(*providerFile)
	if failure != nil {
		return errors.New(failure.Message)
	}
	bind := "127.0.0.1"
	host := ""
	verifier, library, gateway := "", "", ""
	disabled, e := choices.apply(&engine)
	if e != nil {
		return e
	}
	if *hosted {
		*root = "/data"
		bind = "0.0.0.0"
		*port, e = strconv.Atoi(os.Getenv("PORT"))
		host = os.Getenv("LC_HOST")
		verifier = os.Getenv("LC_OWNER_SHA256")
		os.Unsetenv("LC_OWNER_SHA256")
		library = os.Getenv("LC_LIBRARY_ID")
		gateway = os.Getenv("LC_GATEWAY_IP")
		if *profile != "" && *profile != "small" {
			return errors.New("hosted profile unavailable")
		}
		*profile = "small"
		debug.SetMemoryLimit(160 * MiB)
		runtime.GOMAXPROCS(1)
		if e != nil || *port < 1 || *port > 65535 {
			return errors.New("hosted runtime requirements unmet")
		}
		if m != nil {
			if *port == 9443 || *init || *live || *sim || *providerFile != "" || len(args) != 1 {
				return errManaged
			}
			*root = managedRoot
			host, library, verifier, gateway = m.authority, m.library, m.verifier, ""
		} else if !hostedSettings(host, verifier, library, gateway) || !hostedRuntime() {
			return errors.New("hosted runtime requirements unmet")
		}
	}
	if *init && *profile == "" {
		*profile = "laptop"
	}
	if e := engine.Probe(); e != nil {
		return errors.New("worker isolation unavailable")
	}
	inventory, e := engine.Inventory()
	if e != nil {
		return errors.New("runtime integrity unavailable. Verify the complete installation")
	}
	if m != nil && !m.checkRestore {
		*init, e = firstStart(*root, library)
		if e != nil {
			return e
		}
	}
	st, e := catalog.OpenBound(*root, *profile, *init, library)
	if errors.Is(e, catalog.ErrMigration) {
		return e
	}
	if e != nil {
		return errors.New("cannot open library. Check --init, private permissions, lock, profile, schema and integrity")
	}
	defer st.Close()
	if st.Limits.Profile == "small" {
		debug.SetMemoryLimit(160 * MiB)
	}
	if engine.ProbeRuntime(filepath.Join(st.Root, "scratch"), st.Limits) != nil {
		return errors.New("numerical worker isolation unavailable. Run the probe on the installed runtime and check scratch storage")
	}
	if m != nil && m.checkRestore {
		return checkRestore(st, library)
	}
	input, e := os.Open(binary)
	if e != nil {
		return errors.New("binary unavailable")
	}
	sum, _, e := Hash(input)
	input.Close()
	if e != nil {
		return errors.New("cannot digest binary")
	}
	sqlite := database.Version + " " + database.Source
	env := Map{"implementations": runner.Implementations(), "runtime": inventory, "duckdbBufferMiB": st.Limits.Buffer, "build": revision, "binary": sum, "os": runtime.GOOS, "arch": runtime.GOARCH, "go": runtime.Version(), "sqlite": sqlite, "threads": 1, "seed": nil, "timezone": "UTC", "timeData": "fixed UTC, TZif v1, no transitions or leap seconds", "locale": "C", "tolerances": verification.Policy()}
	env["samplingKeys"] = "nonblank@1"
	env["numericLevels"] = api.NumericLevels
	env["sqliteBuild"] = Map{"driver": database.Driver, "options": database.Options, "sha256": Sum([]byte(database.Text()))}
	ln, e := net.Listen("tcp", net.JoinHostPort(bind, strconv.Itoa(*port)))
	if e != nil {
		return errors.New("port unavailable")
	}
	defer ln.Close()
	if !*hosted {
		host = ln.Addr().String()
	}
	auth, code := api.NewAccess(verifier)
	auth.Gateway = gateway
	auth.MutualTLS = m != nil
	app, e := api.New(st, engine, auth, host, env, *live, *sim, disabled, providerLimits)
	if e != nil {
		return errors.New("could not reconcile jobs")
	}
	defer app.Close()
	if !*hosted {
		fmt.Printf("Open http://%s/\nOne-use code (5 min): %s\n", host, code)
	}
	server := &http.Server{Handler: app, ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 120 * time.Second, WriteTimeout: time.Duration(max(180, st.Limits.Deadline+60)) * time.Second, IdleTimeout: 30 * time.Second, MaxHeaderBytes: 16384, ErrorLog: log.New(io.Discard, "", 0)}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	closed := make(chan struct{})
	go func() {
		<-ctx.Done()
		app.Stop()
		deadline, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		if server.Shutdown(deadline) != nil {
			_ = server.Close()
		}
		close(closed)
	}()
	if m != nil {
		fmt.Println("Managed runtime verified", revision, runtime.GOOS, runtime.GOARCH, sum)
		e = serveManaged(server, ln, m.credentials)
	} else {
		e = server.Serve(limitConnections(ln, 64*st.Limits.Slots))
	}
	if e == http.ErrServerClosed {
		<-closed
		return nil
	}
	return errors.New("listener stopped")
}
