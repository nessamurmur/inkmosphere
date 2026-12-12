package main

import (
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"strings"
)

func linkedDirectory(sheets, key string) (string, error) {
	// A missing or malformed key must never reopen the standalone journal.
	if _, err := hex.DecodeString(key); err != nil || len(key) != 64 || key != strings.ToLower(key) {
		return "", errors.New("update the project plugin and reopen paper from the original chat")
	}
	if err := checkDirs(sheets, "linked", key); err != nil {
		return "", err
	}
	return filepath.Join(sheets, "linked", key), nil
}

// The plugin owns both pipes. No HTTP consumer can attach a session or ask
// which one owns the window. The agent's ID and transcript stay with it.
type conversation struct {
	outgoing chan object
}

func isPipe(file *os.File) bool {
	info, err := file.Stat()
	// Node can implement stdio pipes with socket pairs on Unix.
	return err == nil && info.Mode()&(os.ModeNamedPipe|os.ModeSocket) != 0
}

func newConversation() *conversation {
	return &conversation{outgoing: make(chan object, 8)}
}

// Never block the paper lock behind a busy, disconnected or stopped reader.
func (c *conversation) send(msg object) bool {
	select {
	case c.outgoing <- msg:
		return true
	default:
		return false
	}
}

func (s *server) receipt(id, kind string) {
	s.Lock()
	defer s.Unlock()
	a := s.active
	if s.chat == nil || a == nil || a.id != id || a.expired() || a.snap.meta().Revision != len(s.book.events) {
		return
	}
	switch a.delivery {
	case "offered":
		// The conversation checks its connection before claiming this ID.
		// Replacing, editing or closing the page revokes an outstanding offer.
		if kind == "claim" {
			a.delivery = "sending"
			if !s.chat.send(object{"kind": "prompt", "id": id, "scope": a.snap.meta().Scope, "png": a.snap.PNG, "voice": a.snap.Voice}) {
				a.delivery = "unavailable"
			}
		} else if kind == "unavailable" {
			a.delivery = kind
		}
	case "sending":
		if kind == "queued" || kind == "uncertain" || kind == "unavailable" {
			a.delivery = kind
		}
	}
}

func (s *server) serveConversation(in io.Reader, out io.Writer) {
	// End the linked window on EOF. Never search for another chat.
	done := make(chan struct{})
	go func() {
		defer close(done)
		dec := json.NewDecoder(in)
		for {
			var ack struct{ Kind, ID string }
			if dec.Decode(&ack) != nil {
				return
			}
			s.receipt(ack.ID, ack.Kind)
		}
	}()
	defer s.stop()
	enc := json.NewEncoder(out)
	if enc.Encode(object{"kind": "ready"}) != nil {
		return
	}
	for {
		select {
		case <-done:
			return
		case msg := <-s.chat.outgoing:
			if enc.Encode(msg) != nil {
				return
			}
		}
	}
}
