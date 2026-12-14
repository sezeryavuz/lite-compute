// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"encoding/json/jsontext"
	json "encoding/json/v2"
	"slices"
)

// The reviewed record shape requires metadata.access_right=open. Other
// access fields, if present, can only narrow this. Do not treat a hidden
// attachment as public on the strength of its parent or a download URL.
type visibility struct {
	AccessLevel  jsontext.Value `json:"access"`
	Visibility   jsontext.Value `json:"visibility"`
	AccessStatus jsontext.Value `json:"access_status"`
	Withdrawn    jsontext.Value `json:"withdrawn"`
	Deleted      jsontext.Value `json:"deleted"`
	Hidden       jsontext.Value `json:"hidden"`
	Restricted   jsontext.Value `json:"restricted"`
	IsRestricted jsontext.Value `json:"is_restricted"`
	IsPublic     jsontext.Value `json:"is_public"`
	Public       jsontext.Value `json:"public"`
	Embargoed    jsontext.Value `json:"embargoed"`
}

func allowedWord(raw jsontext.Value, words ...string) bool {
	if len(raw) == 0 {
		return true
	}
	var s string
	return json.Unmarshal(raw, &s) == nil && slices.Contains(words, s)
}
func publicWord(raw jsontext.Value) bool { return allowedWord(raw, "open", "public") }
func (v visibility) visible() bool {
	for _, condition := range []jsontext.Value{v.Withdrawn, v.Deleted, v.Hidden, v.Restricted, v.IsRestricted, v.Embargoed} {
		if len(condition) > 0 && string(condition) != "false" {
			return false
		}
	}
	for _, condition := range []jsontext.Value{v.IsPublic, v.Public} {
		if len(condition) > 0 && string(condition) != "true" {
			return false
		}
	}
	if !publicWord(v.Visibility) || !publicWord(v.AccessStatus) {
		return false
	}
	return publicWord(v.AccessLevel)
}

type attachment struct {
	File
	visibility
	Right  jsontext.Value `json:"access_right"`
	Status jsontext.Value `json:"status"`
}

func (a attachment) eligible() bool {
	return a.visible() && publicWord(a.Right) && allowedWord(a.Status, "completed", "published", "available") && a.File.valid()
}
