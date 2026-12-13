// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"net/netip"
	"testing"
)

// Literal addresses only. Never perform DNS or connect to any address.
func TestDeliveryAddressSpace(t *testing.T) {
	for _, s := range []string{
		"100:0:0:1::1", "5f00::1", "fec0::1", "3ffe::1", "4000::1", "1::1",
		"168.63.129.16", "::ffff:168.63.129.16", "::ffff:8.8.8.8%scope",
		"64:ff9b::808:808", "64:ff9b:1::1", "2001::1", "2001:db8::1", "2002::1",
		"3fff::1", "3fff:fff::1", "::ffff:127.0.0.1", "2001:4860::8888%scope",
	} {
		if public(netip.MustParseAddr(s)) {
			t.Errorf("not an eligible provider address %s", s)
		}
	}
	for _, s := range []string{"8.8.8.8", "::ffff:8.8.8.8", "2001:4860:4860::8888", "2606:4700:4700::1111"} {
		if !public(netip.MustParseAddr(s)) {
			t.Errorf("expected global address %s", s)
		}
	}
}
