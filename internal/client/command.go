// SPDX-License-Identifier: Apache-2.0
package client

import (
	"bytes"
	"fmt"
	"io"
	"os"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func help() {
	fmt.Println("LiteCompute client", Version)
	fmt.Println("  litecompute client [--profile local|hosted] [--write] TOOL < request.json")
	fmt.Println("  litecompute client schema TOOL")
	fmt.Println("  litecompute mcp [--profile local|hosted] [--write]")
	fmt.Println("JSON in and out. Set LITECOMPUTE_URL and a scoped LITECOMPUTE_TOKEN in the private process environment.")
	fmt.Println("For mutual TLS use --profile hosted and a private LITECOMPUTE_MTLS_DIR.")
	fmt.Println("Read-only by default. --write also requires a server budget and the corresponding grants.")
	for _, t := range tools {
		fmt.Printf("  %-13s %s\n", t.name, t.summary)
	}
}

func Main(args []string) int {
	mode, args := args[0], args[1:]
	if len(args) == 1 && (args[0] == "--help" || args[0] == "help") || len(args) == 0 && mode == "client" {
		help()
		return 0
	}
	if len(args) == 2 && mode == "client" && args[0] == "schema" {
		if t := find(args[1]); t != nil {
			fmt.Println(string(Canon(t.definition())))
			return 0
		}
	}
	profile, write := "local", false
	if len(args) >= 2 && args[0] == "--profile" {
		profile = args[1]
		args = args[2:]
	}
	if len(args) > 0 && args[0] == "--write" {
		write = true
		args = args[1:]
	}
	c := connect(profile, write)
	if mode == "mcp" {
		if len(args) != 0 || c == nil {
			fmt.Fprintln(os.Stderr, "Check the profile, service origin and temporary client grant.")
			return 2
		}
		return serve(c, os.Stdin, os.Stdout)
	}
	result, status := failure(invalid)
	if len(args) == 1 && find(args[0]) != nil {
		var b []byte
		var e error
		if info, err := os.Stdin.Stat(); err != nil || info.Mode()&os.ModeCharDevice == 0 {
			b, e = io.ReadAll(io.LimitReader(os.Stdin, maxInput+1))
		}
		if len(b) <= maxInput && len(bytes.TrimSpace(b)) == 0 {
			b = []byte("{}")
		}
		var a Map
		if e == nil && len(b) <= maxInput && Decode(b, &a) == nil && a != nil {
			result, status = c.call(args[0], a)
		}
	}
	fmt.Println(string(Canon(result)))
	return status
}
