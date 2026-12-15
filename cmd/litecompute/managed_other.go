//go:build !linux

// SPDX-License-Identifier: Apache-2.0
package main

func managedHost(bool) bool     { return false }
func sealManaged(bool) error    { return errManaged }
func managedBoundary(bool) bool { return false }
