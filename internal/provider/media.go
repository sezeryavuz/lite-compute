// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"mime"
	"net/http"
	"path/filepath"
	"strings"
)

// A missing or generic file label still requires the integrity, prefix
// and isolated reader checks. An explicit conflict always blocks the file.
func compatibleMedia(h http.Header, file *File) bool {
	if len(h.Values("Content-Range")) > 0 || len(h.Values("Content-Encoding")) > 1 {
		return false
	}
	values := h.Values("Content-Type")
	if len(values) == 0 {
		return true
	}
	if len(values) != 1 {
		return false
	}
	media, params, err := mime.ParseMediaType(values[0])
	if err != nil || params["charset"] != "" && !strings.EqualFold(params["charset"], "utf-8") {
		return false
	}
	if file == nil {
		return media == "application/json"
	}
	if media == "application/octet-stream" {
		return true
	}
	ext := filepath.Ext(file.Key)
	if media == "text/plain" && ext != ".parquet" {
		return true
	}
	switch ext {
	case ".csv":
		return media == "text/csv"
	case ".tsv":
		return media == "text/tab-separated-values"
	case ".json":
		return media == "application/json"
	case ".jsonl":
		return media == "application/x-ndjson" || media == "application/jsonl" || media == "application/jsonlines"
	case ".parquet":
		return media == "application/vnd.apache.parquet" || media == "application/x-parquet"
	}
	return false
}
