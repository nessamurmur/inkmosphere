package main

import (
	"context"
	"encoding/json"
	"errors"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"
)

// One short answer can end a linked request in place of a change. The host
// never reads chat history or accepts markup, audio sources or commands.
const maxReply = 240

func plainAnswer(text string) bool {
	if utf8.RuneCountInString(text) > maxReply || strings.TrimSpace(text) != text {
		return false
	}
	word := false
	for _, r := range text {
		if !unicode.IsPrint(r) || r == '<' || r == '>' || r == utf8.RuneError {
			return false
		}
		word = word || unicode.IsLetter(r) || unicode.IsNumber(r)
	}
	return word
}

func (a *share) reply(args map[string]json.RawMessage, revision int) object {
	var text, read string
	var rev int
	if a.delivery == "" || !a.read || len(args) != 4 ||
		json.Unmarshal(args["read_id"], &read) != nil || read != a.readID ||
		json.Unmarshal(args["revision"], &rev) != nil || rev != revision {
		return fail("Read the current linked picture first.")
	}
	if json.Unmarshal(args["text"], &text) != nil || !plainAnswer(text) {
		return fail("Use one short line of plain text, up to 240 characters.")
	}
	if a.proposal != nil || (a.answer != "" && a.answer != text) {
		return fail("This turn already has a response.")
	}
	a.answer = text
	return message("Reply offered for listening. No ink changed.", false)
}

func (s *server) canListen(id string) bool {
	a := s.active
	return a != nil && s.chat != nil && a.id == id && a.delivery == "queued" && a.answer != "" &&
		!a.expired() && a.snap.meta().Revision == len(s.book.events)
}

type speechJob struct {
	target *share
	tab    string
}

var noAnswer = errors.New("reply unavailable. Check the original conversation")
var noSpeaker = errors.New("local voice unavailable. Read the reply in the original chat")

func (s *server) listen(id string, device bool) (any, error) {
	if !s.canListen(id) {
		return nil, noAnswer
	}
	if device || s.voice == nil {
		return object{"text": s.active.answer}, nil
	}
	if s.active.rendering {
		return nil, noSpeaker
	}
	s.active.rendering = true
	return speechJob{s.active, s.tab}, nil
}

// ServeHTTP owns the lock. Drop it during rendering so a withdrawal, new
// tab or edit can revoke this response before it crosses into the browser.
func (s *server) renderAnswer(ctx context.Context, job speechJob, render func(context.Context, string) ([]byte, error)) (any, error) {
	target := job.target
	text := target.answer
	sound, err := func() ([]byte, error) {
		s.Unlock()
		defer s.Lock()
		ctx, cancel := context.WithTimeout(ctx, 8*time.Second)
		defer cancel()
		return render(ctx, text)
	}()
	target.rendering = false
	if s.tab != job.tab || s.active != target || !s.canListen(target.id) {
		return nil, noAnswer
	}
	if err != nil {
		return object{"text": text}, nil
	}
	return object{"wav": sound}, nil
}
