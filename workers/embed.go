// SPDX-License-Identifier: Apache-2.0
// Package workers binds every installed Python entry point to the launcher.
package workers

import "embed"

//go:embed *.py
var Files embed.FS
