// SPDX-License-Identifier: Apache-2.0
package web

import "embed"

//go:embed *.html *.css *.js examples/*
var Files embed.FS
