// SPDX-License-Identifier: Apache-2.0
package migrations

import _ "embed"

//go:embed 001.sql
var Initial string

//go:embed 002.sql
var Membership string
