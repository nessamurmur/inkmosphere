//go:build !linux

package main

import "context"

// Prefer a local Web Speech voice. Never substitute a network service.
func localSpeech(context.Context, string) ([]byte, error) { return nil, noSpeaker }
