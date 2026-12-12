package main

import (
	"context"
	"os"
	"os/exec"
)

// Chromium on Linux may have no local voices. The optional system Flite
// renderer reads a nameless file on tmpfs. Keep the sentence out of shell
// commands, process arguments, filter syntax, persistent files and logs.
func localSpeech(ctx context.Context, text string) ([]byte, error) {
	if !plainAnswer(text) {
		return nil, noSpeaker
	}
	input, err := os.CreateTemp("/dev/shm", "ink-voice-")
	if err != nil {
		return nil, err
	}
	defer input.Close()
	if err = os.Remove(input.Name()); err != nil {
		return nil, err
	}
	if _, err = input.WriteString(text); err != nil {
		return nil, err
	}
	if _, err = input.Seek(0, 0); err != nil {
		return nil, err
	}
	cmd := exec.CommandContext(ctx, "/usr/bin/ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
		"-f", "lavfi", "-i", "flite=textfile=/dev/fd/3:voice=slt",
		"-t", "30", "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1")
	cmd.Env = []string{"LC_ALL=C"}
	cmd.ExtraFiles = []*os.File{input}
	audio, err := cmd.Output()
	// Do not present an unfinished sentence as a complete answer.
	if err != nil || len(audio)%2 != 0 || len(audio) >= 30*16000*2 {
		return nil, noSpeaker
	}
	return audio, nil
}
