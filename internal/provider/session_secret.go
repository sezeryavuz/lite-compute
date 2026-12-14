// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"crypto/aes"
	"crypto/cipher"
	"crypto/rand"
	"crypto/subtle"
	"net/http"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Session-only protection for synthetic credentials. The process holds
// both halves. This prevents a record swap across grants, sessions and
// libraries. It cannot defend against an administrator of the running
// service and supplies no independent storage or persistence authority.
func (p *Manager) credentialed() bool {
	// A missing half must not turn a restricted test into anonymous access.
	return p.current.handle != "" || p.current.sealed != nil || p.wrappingKey != nil
}

func (p *Manager) binding(s session, verb, target string) []byte {
	return Canon([]any{"simulated-test@1", p.libraryEpoch, s.id, s.handle, s.generation,
		s.expiry, p.profile.Provider, p.profile.Version, p.profile.Account, p.profile.Tier,
		"test", verb, target})
}

func ephemeralCipher(key []byte) cipher.AEAD {
	if len(key) != 32 {
		return nil
	}
	block, err := aes.NewCipher(key)
	if err != nil {
		return nil
	}
	aead, err := cipher.NewGCMWithRandomNonce(block)
	if err != nil {
		return nil
	}
	return aead
}

func validFixtureToken(token []byte) bool {
	if len(token) < 16 || len(token) > 512 {
		return false
	}
	for _, b := range token {
		if b < 0x21 || b > 0x7e {
			return false
		}
	}
	return true
}

// Each key encrypts just one record. Seal generates the nonce and prefixes
// it to the ciphertext. Check a full authenticated read before replacing
// the existing grant. A failed rotation leaves the existing grant intact.
func (p *Manager) protect(next session, value []byte) (sealed, key []byte) {
	if !p.simulated || p.libraryEpoch == "" || next.id == "" || next.handle == "" || next.generation == "" {
		return nil, nil
	}
	target, f := endpoint(Action{Op: "test"}, p.effective())
	if f != nil {
		return nil, nil
	}
	key = make([]byte, 32)
	rand.Read(key)
	box := ephemeralCipher(key)
	if box == nil {
		clear(key)
		return nil, nil
	}
	context := p.binding(next, http.MethodGet, target.String())
	sealed = box.Seal(nil, nil, value, context)
	checked, err := box.Open(nil, nil, sealed, context)
	defer clear(checked)
	if err != nil || subtle.ConstantTimeCompare(checked, value) != 1 {
		clear(sealed)
		clear(key)
		return nil, nil
	}
	return sealed, key
}

// Called only inside the final, locked simulated dispatch after ledger
// admission, route, grant, generation, operation and deadline checks.
func (p *Manager) authorizeTest(req *http.Request) bool {
	if !p.simulated || p.libraryEpoch == "" || p.current.handle == "" || p.current.id == "" || p.current.generation == "" {
		return false
	}
	box := ephemeralCipher(p.wrappingKey)
	if box == nil || len(p.current.sealed) < box.Overhead()+16 || len(p.current.sealed) > box.Overhead()+512 {
		return false
	}
	value, err := box.Open(nil, nil, p.current.sealed, p.binding(p.current, req.Method, req.URL.String()))
	defer clear(value)
	if err != nil {
		return false
	}
	req.Header.Set("Authorization", "Bearer "+string(value))
	return true
}
