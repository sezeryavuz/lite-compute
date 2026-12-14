// SPDX-License-Identifier: Apache-2.0
package web

import "embed"

//go:embed *.html *.css *.js openapi.json examples/*
var Files embed.FS
