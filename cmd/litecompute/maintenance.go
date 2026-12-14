// SPDX-License-Identifier: Apache-2.0
package main

import (
	"errors"
	"flag"
	"fmt"
	"os"

	"github.com/sezeryavuz/lite-compute/internal/api"
	"github.com/sezeryavuz/lite-compute/internal/catalog"
	"github.com/sezeryavuz/lite-compute/internal/model"
)

func maintenance(operation string, args []string) error {
	fs := flag.NewFlagSet(operation, flag.ContinueOnError)
	root := fs.String("data", "", "private library directory")
	var dst, from, sha, controls, controlSHA string
	if operation == "verify-backup" {
		from := fs.String("from", "", "private snapshot directory")
		sum := fs.String("sha256", "", "independently retained checksum of index.json")
		if fs.Parse(args) != nil || fs.NArg() != 0 || *root != "" || *from == "" || *sum == "" {
			return errors.New("supply a snapshot and its trusted index checksum")
		}
		n, e := catalog.VerifySnapshot(*from, *sum)
		if e != nil {
			return errors.New("snapshot verification failed. Preserve the original and check the trusted index")
		}
		fmt.Println(n)
		return nil
	}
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
	// Preserve the written parent path. The catalogue resolves its links
	// before interpreting any subsequent parent-directory components.
	if operation == "migrate" {
		result, err := catalog.Migrate(*root, dst, revision, api.MethodInventory())
		if err != nil {
			return errors.New("migration refused. Preserve the library and snapshot, then check the prior format, lock, drain and disk space")
		}
		fmt.Println(string(model.Canon(result)))
		return nil
	}
	if _, err := os.Lstat(dst); !errors.Is(err, os.ErrNotExist) {
		return errors.New("use a fresh destination")
	}
	s, e := catalog.Open(*root, "", false)
	if e != nil {
		return errors.New("cannot lock and verify library")
	}
	defer s.Close()
	var sum string
	if operation == "backup" {
		sum, e = s.Backup(dst, revision, api.MethodInventory())
	} else {
		sum, e = s.ExportControls(dst)
	}
	if e != nil {
		return errors.New("maintenance failed. Check drain, space, integrity and destination")
	}
	fmt.Println(sum)
	return nil
}
func policy(args []string) error {
	fs := flag.NewFlagSet("policy", flag.ContinueOnError)
	root := fs.String("data", "", "private library directory")
	settings := fs.String("file", "", "reviewed JSON limits")
	revision := fs.String("confirm", "", "dry-run revision")
	backup := fs.String("backup-sha256", "", "verified rollback index")
	if fs.Parse(args) != nil || fs.NArg() != 0 || *root == "" || *settings == "" {
		return errors.New("supply a library and a policy file")
	}
	f, e := os.Lstat(*settings)
	if e != nil || !f.Mode().IsRegular() || f.Size() > 16384 {
		return errors.New("check policy file")
	}
	b, e := os.ReadFile(*settings)
	if e != nil {
		return errors.New("could not read policy")
	}
	review, e := catalog.Policy(*root, b, *revision, *backup)
	if e != nil {
		return errors.New("policy refused. Check limits, drain, revision and rollback snapshot")
	}
	fmt.Println(string(model.Canon(review)))
	return nil
}
