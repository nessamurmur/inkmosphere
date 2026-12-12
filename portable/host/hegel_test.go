//go:build hegel

package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"testing"
	"time"

	"hegel.dev/go/hegel"
)

func TestHegelRecoverOneHistory(t *testing.T) {
	hegel.Test(t, func(ht *hegel.T) {
		file := filepath.Join(ht.TempDir(), "paper")
		j, err := openJournal(file)
		if err != nil {
			ht.Fatal(err)
		}
		n := hegel.Draw(ht, hegel.Integers(1, 9))
		events := make([]event, n)
		for i := range events {
			x := hegel.Draw(ht, hegel.Integers(-4000000, 4000000))
			events[i] = event{fmt.Sprintf("ink-%d", i), i, json.RawMessage(fmt.Sprintf(`{"kind":"draw","points":[[%d,7]]}`, x))}
			if err := j.append(events[i]); err != nil {
				ht.Fatal(err)
			}
		}
		original, err := os.ReadFile(file)
		if err != nil {
			ht.Fatal(err)
		}
		cut := hegel.Draw(ht, hegel.Integers(0, len(original)))
		if err := os.Truncate(file, int64(cut)); err != nil {
			ht.Fatal(err)
		}
		after, err := openJournal(file)
		if err != nil {
			ht.Fatal(err)
		}
		if len(after.events) != bytes.Count(original[:cut], []byte("\n")) {
			ht.Fatal("recovered partial record")
		}
		for _, e := range events {
			if err := after.append(e); err != nil {
				ht.Fatal(err)
			}
		}
		reuse := hegel.Draw(ht, hegel.Integers(0, n-1))
		edit := events[reuse]
		switch hegel.Draw(ht, hegel.Integers(0, 2)) {
		case 0:
			ht.Event("different change")
			edit.Change = json.RawMessage(`{"kind":"erase","stroke_id":1}`)
		case 1:
			ht.Event("different id at old base")
			edit.ID = "different"
		case 2:
			ht.Event("old id at new base")
			edit.Base = n
		}
		if after.append(edit) == nil {
			ht.Fatalf("accepted conflicting event id=%s base=%d", edit.ID, edit.Base)
		}
		got, err := os.ReadFile(file)
		if err != nil || !bytes.Equal(got, original) || len(after.events) != n {
			ht.Fatal("retry changed saved bytes")
		}
	}, hegel.WithTestCases(500))
}

func TestHegelBoundProposal(t *testing.T) {
	hegel.Test(t, func(ht *hegel.T) {
		rev := hegel.Draw(ht, hegel.Integers(1, 18))
		target := hegel.Draw(ht, hegel.Integers(1, rev))
		picture := snapshot{PNG: "line", Ink: json.RawMessage(fmt.Sprintf(`{"scope":"line","revision":%d,"stroke_id":%d}`, rev, target))}
		a := &share{id: "current", readID: "read", snap: picture, expires: time.Now().Add(time.Hour)}
		s := &server{book: &journal{events: make([]event, rev)}, active: a}
		saved := rev
		call := func(name string, input object) bool {
			b, err := json.Marshal(input)
			if err != nil {
				ht.Fatal(err)
			}
			req := toolRequest{Name: name}
			if err := json.Unmarshal(b, &req.Args); err != nil {
				ht.Fatal(err)
			}
			return s.tool(req)["isError"] == false
		}
		live, read := true, false
		pending := ""
		actions := []string{"animate_arrow_right", "animate_left_to_right", "unclear", "unsupported", "keep"}
		for range hegel.Draw(ht, hegel.Integers(5, 25)) {
			switch hegel.Draw(ht, hegel.Integers(0, 15)) {
			case 0:
				a.expires = time.Unix(0, 0)
				live = false
			case 1:
				s.active = nil
				live = false
			case 2:
				s.book.events = make([]event, rev+1)
				saved = rev + 1
				live = false
			case 3, 4, 5:
				if call("read_sheet", object{"share_id": "current"}) != live {
					ht.Fatal("wrong read decision")
				}
				read = live
			default:
				action := actions[hegel.Draw(ht, hegel.Integers(0, len(actions)-1))]
				args := object{"share_id": "current", "read_id": "read", "action": action, "stroke_id": target, "revision": rev}
				bad := hegel.Draw(ht, hegel.Integers(0, 10))
				switch bad {
				case 1:
					args["share_id"] = "foreign"
				case 2:
					args["read_id"] = "old"
				case 3:
					args["revision"] = rev - 1
				case 4:
					args["stroke_id"] = target + 1
				case 5:
					args["keep"] = true
				}
				want := live && read && action != "keep" && (bad == 0 || bad > 5) && (pending == "" || pending == action)
				if call("propose_edit", args) != want {
					ht.Fatal("proposal acceptance differs from share model")
				}
				if want {
					pending = action
					ht.Event("accepted preview")
				}
			}
			if pending == "" && a.proposal != nil || pending != "" && a.proposal["action"] != pending {
				ht.Fatal("wrong pending action")
			}
			if len(s.book.events) != saved {
				ht.Fatal("tool call changed saved ink")
			}
			if s.active != nil && s.active.snap.PNG != "line" {
				ht.Fatal("request replaced frozen image")
			}
		}
	}, hegel.WithTestCases(500))
}
