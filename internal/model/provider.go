// SPDX-License-Identifier: Apache-2.0
package model

// LastProviderTime is the last UTC millisecond with a four-digit year.
// An observation later than this cannot enable a send in any reviewed
// access period. Read older, larger timestamps conservatively.
const LastProviderTime int64 = 253402300799999

// ProviderWindow contains no identity or response content. Dispatch and
// recovery must agree on the exact durable representation.
type ProviderWindow struct {
	Known     bool  `json:"known"`
	Remaining int   `json:"remaining"`
	PerMinute int   `json:"perMinute"`
	Until     int64 `json:"untilMs"`
}

func ReadProviderWindow(data []byte) (ProviderWindow, bool) {
	var window ProviderWindow
	if !DecodeOptions(data, &window, 4) || window.Until <= 0 ||
		window.Remaining < 0 || window.Remaining >= 1<<31 || window.PerMinute < 0 || window.PerMinute >= 1<<31 ||
		!window.Known && (window.Remaining != 0 || window.PerMinute == 0) {
		return ProviderWindow{}, false
	}
	window.Until = min(window.Until, LastProviderTime)
	return window, true
}
