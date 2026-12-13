// SPDX-License-Identifier: Apache-2.0
// Package packaging records the reviewed acquisition and installation identities.
package packaging

import _ "embed"

//go:embed runtime.lock.json
var Lock []byte

//go:embed runtime.tree.json
var Trees []byte
