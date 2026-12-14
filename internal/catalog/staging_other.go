// SPDX-License-Identifier: Apache-2.0
//go:build !linux

package catalog

import "os"

func releaseSourcePages(*os.File, int64) {}

type stagedPages struct{}

func (*stagedPages) written(*os.File, int) error { return nil }
