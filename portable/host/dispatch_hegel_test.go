//go:build hegel

package main

import (
	"encoding/json"
	"os/exec"
	"testing"
	"time"

	"hegel.dev/go/hegel"
)

type rule struct {
	Phase   string
	Receipt string
	Current bool
}
type transition struct {
	Next     string
	Disclose bool
}

// Ask the executable reference used in the Lynx proof for its complete
// finite state table once. Generated traces then exercise actual Go receipts.
func loadReference(t *testing.T, module, expr string, rows any) {
	t.Helper()
	beam := t.TempDir()
	if log, err := exec.Command("erlc", "-o", beam, "../../proofs/"+module+".erl").CombinedOutput(); err != nil {
		t.Fatalf("compile %s: %v %s", module, err, log)
	}
	data, err := exec.Command("erl", "-noshell", "-pa", beam, "-eval", expr).Output()
	if err != nil {
		t.Fatal(err)
	}
	if err = json.Unmarshal(data, rows); err != nil {
		t.Fatal(err)
	}
}

func decisionTable(t *testing.T) map[rule]transition {
	t.Helper()
	expr := `Rules = [begin
      {Next, Send} = dispatch_laws:step(Phase, Receipt, Current),
      #{phase=>Phase,receipt=>Receipt,current=>Current,next=>Next,disclose=>Send}
    end || Phase <- [offered,sending,queued,uncertain,unavailable],
           Receipt <- [claim,queued,uncertain,unavailable,unknown],
           Current <- [false,true]],
    io:put_chars(json:encode(Rules)), halt().`
	var rows []struct {
		rule
		transition
	}
	loadReference(t, "dispatch_laws", expr, &rows)
	table := map[rule]transition{}
	for _, row := range rows {
		table[row.rule] = row.transition
	}
	if len(table) != 50 {
		t.Fatal("incomplete dispatch model")
	}
	return table
}

func TestHegelOnePrivateClaim(t *testing.T) {
	table := decisionTable(t)
	kinds := []string{"claim", "claim", "queued", "uncertain", "unavailable", "unknown"}
	hegel.Test(t, func(ht *hegel.T) {
		a := &share{id: "current", delivery: "offered", expires: time.Now().Add(time.Hour),
			snap: snapshot{Voice: "words", PNG: "pixels", Ink: json.RawMessage(`{"scope":"sheet","revision":1}`)}}
		s := &server{book: &journal{events: make([]event, 1)}, active: a, chat: newConversation()}
		phase := "offered"
		count := 0
		for range hegel.Draw(ht, hegel.Integers(2, 24)) {
			kind := kinds[hegel.Draw(ht, hegel.Integers(0, len(kinds)-1))]
			id := "current"
			switch hegel.Draw(ht, hegel.Integers(0, 19)) {
			case 0, 1:
				id = "old"
			case 2:
				a.expires = time.Unix(0, 0)
			case 3:
				s.active = nil
			case 4:
				s.book.events = make([]event, 2)
			}
			current := s.active != nil && id == "current" && a.expires.After(time.Unix(1, 0)) && len(s.book.events) == 1
			want, ok := table[rule{phase, kind, current}]
			if !ok {
				ht.Fatal("missing transition")
			}
			s.receipt(id, kind)
			sent := false
			select {
			case body := <-s.chat.outgoing:
				sent = true
				count++
				if body["id"] != "current" || body["png"] != "pixels" || body["voice"] != "words" || body["kind"] != "prompt" {
					ht.Fatal("wrong payload")
				}
			default:
			}
			if a.delivery != want.Next || sent != want.Disclose || count > 1 || len(s.chat.outgoing) != 0 {
				ht.Fatalf("receipt violated dispatch model in %s on %s (current=%v)", phase, kind, current)
			}
			phase = want.Next
		}
		if count == 1 {
			ht.Event("one prompt")
		} else {
			ht.Event("no prompt")
		}
	}, hegel.WithTestCases(500))
}
