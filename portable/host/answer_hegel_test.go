//go:build hegel

package main

import (
	"encoding/json"
	"testing"
	"time"

	"hegel.dev/go/hegel"
)

func TestHegelReplyNeverLeavesTheWrongSheet(t *testing.T) {
	type query struct {
		Phase                  string
		Current, Ready, Listen bool
	}
	type result struct{ Available, Speak bool }
	var rows []struct {
		query
		result
	}
	loadReference(t, "answer_laws", `Rules=[begin
      {Available,Speak}=answer_laws:view(Current,Phase,Ready,Op),
      #{phase=>Phase,current=>Current,ready=>Ready,listen=>Op=:=listen,available=>Available,speak=>Speak}
    end || Phase<-[offered,sending,queued,uncertain,unavailable],Current<-[true,false],
           Ready<-[true,false],Op<-[listen,poll]],
    io:put_chars(json:encode(Rules)),halt().`, &rows)
	model := map[query]result{}
	for _, r := range rows {
		model[r.query] = r.result
	}
	if len(model) != 40 {
		t.Fatal("missing Lynx states")
	}
	hegel.Test(t, func(ht *hegel.T) {
		for range hegel.Draw(ht, hegel.Integers(3, 15)) {
			phase := []string{"offered", "sending", "queued", "queued", "uncertain", "unavailable"}[hegel.Draw(ht, hegel.Integers(0, 5))]
			a := &share{id: "here", delivery: phase, expires: time.Now().Add(time.Minute), snap: snapshot{
				Ink: json.RawMessage(`{"revision":1}`),
			}}
			ready := hegel.Draw(ht, hegel.Integers(0, 1)) == 1
			if ready {
				a.answer = question
			}
			s := &server{chat: newConversation(), active: a, book: &journal{events: make([]event, 1)}, tab: "this tab", key: "paper"}
			mismatch := hegel.Draw(ht, hegel.Integers(0, 9))
			id, tab := "here", s.tab
			switch mismatch {
			case 0:
				s.active = nil
			case 1:
				s.chat = nil
			case 2:
				id = "other"
			case 3:
				a.expires = time.Unix(0, 0)
			case 4:
				s.book.events = make([]event, 2)
			case 5:
				tab = "another tab"
			}
			n := len(s.book.events)
			listen := hegel.Draw(ht, hegel.Integers(0, 1)) == 1
			q := query{phase, mismatch > 5, ready, listen}
			want, ok := model[q]
			if !ok {
				ht.Fatal("missing answer model transition")
			}
			if listen {
				body, code := pageRequest(s, object{"op": "listen", "device": true, "id": id, "tab": tab})
				if body == nil || (code == 200) != want.Speak || (body["text"] == question) != want.Speak {
					ht.Fatal("playback violated the reply model", q)
				}
			} else {
				body, code := pageRequest(s, object{"op": "poll", "id": id, "tab": tab})
				if body == nil || (code == 200) != (tab == s.tab) || (body["answer"] == true) != want.Available || body["text"] != nil || body["pcm"] != nil {
					ht.Fatal("poll violated the reply model", q)
				}
			}
			if len(s.book.events) != n || a.proposal != nil || s.chat != nil && len(s.chat.outgoing) != 0 {
				ht.Fatal("listening mutated paper or sent a turn")
			}
		}
	})
}
