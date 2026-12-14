// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"strings"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
)

// FileOrigin is the public projection of a completed transfer. Never
// serialize a lookup action, credential, search or connection handle here.
type FileOrigin struct {
	Record   string `json:"recordId"`
	Version  string `json:"versionDoi"`
	Key      string `json:"fileKey"`
	Checksum string `json:"checksum"`
	Metadata string `json:"metadataDigest"`
}

// Consistent checks the sender's declaration without any network access.
// A legacy MD5 is descriptive. The separately supplied SHA-256 always
// identifies the original bytes for a replay.
func (o FileOrigin) Consistent(r catalog.Rights, raw string, size int64) bool {
	file := File{Key: o.Key, Checksum: o.Checksum, Size: size}
	return r.Fetch && r.Source == "Zenodo" && r.Version == o.Version &&
		number.MatchString(o.Record) && doi.MatchString(o.Version) && file.valid() &&
		len(o.Metadata) == 64 && strings.Trim(o.Metadata, "0123456789abcdef") == "" &&
		len(raw) == 64 && strings.Trim(raw, "0123456789abcdef") == "" &&
		(strings.HasPrefix(o.Checksum, "md5:") || o.Checksum == "sha256:"+raw)
}
