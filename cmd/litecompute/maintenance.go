// SPDX-License-Identifier: Apache-2.0
package main

import (
	"errors"
	"flag"
	"fmt"
	"os"
	"path/filepath"

	"github.com/sezeryavuz/lite-compute/internal/api"
	"github.com/sezeryavuz/lite-compute/internal/catalog"
)

func maintenance(operation string, args []string) error {
	fs := flag.NewFlagSet(operation, flag.ContinueOnError)
	root := fs.String("data", "", "private library directory")
	var dst, from, sha, controls, controlSHA string
	if operation == "restore" {
		fs.StringVar(&from, "from", "", "verified snapshot directory")
		fs.StringVar(&sha, "sha256", "", "trusted index checksum")
		fs.StringVar(&controls, "controls", "", "latest separately retained controls file")
		fs.StringVar(&controlSHA, "controls-sha256", "", "trusted controls checksum")
	} else {
		fs.StringVar(&dst, "out", "", "new snapshot directory or new controls file")
	}
	if e := fs.Parse(args); e != nil || fs.NArg() != 0 || *root == "" {
		return errors.New("check maintenance arguments")
	}
	if operation == "restore" {
		if from == "" || controls == "" || catalog.Restore(*root, from, sha, controls, controlSHA) != nil {
			return errors.New("restore refused. Preserve failed state, verify controls, disk, inputs and a new private destination")
		}
		fmt.Println("Restored and verified. Provider connections remain closed.")
		return nil
	}
	if dst == "" {
		return errors.New("a new output is required")
	}
	dest, e := filepath.Abs(dst)
	if e != nil {
		return errors.New("invalid destination")
	}
	if _, err := os.Lstat(dest); !errors.Is(err, os.ErrNotExist) {
		return errors.New("use a fresh destination")
	}
	s, e := catalog.Open(*root, "", false)
	if e != nil {
		return errors.New("cannot lock and verify library")
	}
	defer s.Close()
	var sum string
	if operation == "backup" {
		sum, e = s.Backup(dest, revision, api.MethodInventory())
	} else {
		sum, e = s.ExportControls(dest)
	}
	if e != nil {
		return errors.New("maintenance failed. Check drain, space, integrity and destination")
	}
	fmt.Println(sum)
	return nil
}
