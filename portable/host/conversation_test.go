package main

import (
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestLinkedDirectory(t *testing.T) {
	sheets := t.TempDir()
	a, b := strings.Repeat("a", 64), strings.Repeat("0", 64)
	first, err := linkedDirectory(sheets, a)
	if err != nil || first != filepath.Join(sheets, "linked", a) {
		t.Fatal("unexpected linked directory", err)
	}
	other, err := linkedDirectory(sheets, b)
	if err != nil || other == first || other == sheets {
		t.Fatal("paper collision", err)
	}
	for _, key := range []string{"", "..", a[:63], a + "0", strings.ToUpper(a), strings.Repeat("/", 64), strings.Repeat("g", 64)} {
		if _, err := linkedDirectory(sheets, key); err == nil {
			t.Fatal("accepted invalid key")
		}
	}
}

func ask(s *server, ticket uint64) object {
	return object{"op": "ask", "ticket": ticket, "picture": object{
		"voice": "circle this", "png": "cropped", "ink": object{
			"scope": "region", "size": []int{150, 90}, "revision": len(s.book.events), "strokes": []int{1},
		},
	}}
}
func emptyPipe(t *testing.T, s *server) {
	t.Helper()
	select {
	case <-s.chat.outgoing:
		t.Fatal("unexpected dispatch")
	default:
	}
}
func sent(t *testing.T, s *server) object {
	t.Helper()
	select {
	case m := <-s.chat.outgoing:
		return m
	default:
		t.Fatal("missing dispatch")
		return nil
	}
}

func TestDirectIsExplicitSingleUseAndBoundToTheLatestSheet(t *testing.T) {
	s := scenario(t)
	issue(t, s, ask(s, 1), false)
	s.chat = newConversation()
	// Merely copying an MCP request does not trigger delivery.
	lineShare(t, s)
	emptyPipe(t, s)
	id := issue(t, s, ask(s, 1), true)["id"].(string)
	offer := sent(t, s)
	if offer["kind"] != "offer" || offer["id"] != id || len(offer) != 2 {
		t.Fatal("premature disclosure")
	}
	issue(t, s, ask(s, 1), false)
	s.receipt(id, "queued")
	s.receipt("foreign", "claim")
	execute(t, s, "read_sheet", object{"share_id": id}, false)
	emptyPipe(t, s)
	s.receipt(id, "claim")
	p := sent(t, s)
	if p["kind"] != "prompt" || p["png"] != "cropped" || p["voice"] != "circle this" || p["scope"] != "region" || p["id"] != id || len(p) != 5 {
		t.Fatal("wrong capture")
	}
	s.receipt(id, "claim")
	s.receipt(id, "queued")
	s.receipt(id, "uncertain")
	if issue(t, s, object{"op": "poll", "id": id}, true)["delivery"] != "queued" {
		t.Fatal("lost queue confirmation")
	}
	emptyPipe(t, s)
	if len(s.book.events) != 1 {
		t.Fatal("talk changed the journal")
	}
}
func TestUnclaimedTurnCanBeRevoked(t *testing.T) {
	for _, mode := range []string{"save", "withdraw", "close", "open", "replace", "expire", "unavailable"} {
		t.Run(mode, func(t *testing.T) {
			s := scenario(t)
			s.chat = newConversation()
			id := issue(t, s, ask(s, 1), true)["id"].(string)
			sent(t, s)
			switch mode {
			case "expire":
				s.active.expires = time.Now().Add(-time.Second)
			case "replace":
				lineShare(t, s)
			case "unavailable":
				s.receipt(id, "unavailable")
			default:
				issue(t, s, object{"op": mode, "event": stroke(1), "id": id}, true)
			}
			s.receipt(id, "claim")
			execute(t, s, "read_sheet", object{"share_id": id}, false)
			emptyPipe(t, s)
		})
	}
}

func TestUncertainPromptDoesNotRetryOrLeak(t *testing.T) {
	s := scenario(t)
	s.chat = newConversation()
	id := issue(t, s, ask(s, 1), true)["id"].(string)
	sent(t, s)
	s.receipt(id, "claim")
	sent(t, s)
	s.receipt(id, "uncertain")
	s.receipt(id, "claim")
	execute(t, s, "read_sheet", object{"share_id": id}, false)
	if issue(t, s, object{"op": "poll", "id": id}, true)["delivery"] != "uncertain" {
		t.Fatal("missing failure")
	}
	issue(t, s, ask(s, 1), false)
	emptyPipe(t, s)
	again := issue(t, s, ask(s, 2), true)["id"].(string)
	if again == id || sent(t, s)["id"] != again {
		t.Fatal("retry reused earlier offer")
	}
}
