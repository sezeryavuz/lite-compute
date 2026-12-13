package web

import "embed"

//go:embed *.html *.css *.js examples/*
var Files embed.FS
