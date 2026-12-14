// SPDX-License-Identifier: Apache-2.0
package catalog

import "testing"

func TestEffectivePragmas(t *testing.T) {
	s := openTest(t)
	for _, cmd := range []string{"foreign_keys=OFF", "trusted_schema=ON", "secure_delete=OFF", "busy_timeout=0", "temp_store=FILE", "synchronous=NORMAL", "journal_mode=TRUNCATE"} {
		if !connectionPolicy(s.DB) {
			t.Fatal("lost connection policy on reconnect")
		}
		if _, e := s.DB.Exec("PRAGMA " + cmd); e != nil {
			t.Fatal(e)
		}
		if connectionPolicy(s.DB) {
			t.Fatal("accepted changed pragma", cmd)
		}
		s.DB.SetMaxIdleConns(0)
		s.DB.SetMaxIdleConns(1)
	}
	if !connectionPolicy(s.DB) {
		t.Fatal("lost final connection policy")
	}
	if _, e := s.DB.Exec("PRAGMA trusted_schema=ON"); e != nil {
		t.Fatal(e)
	}
	if s.Verify() == nil || !s.SpaceUnsafe() {
		t.Fatal("failed to quarantine changed connection")
	}
}
