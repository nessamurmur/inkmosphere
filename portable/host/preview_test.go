package main

import (
	"testing"
	"time"
)

func TestLinkedInkRequiresExactReadAndNeverSaves(t *testing.T) {
	for _, scope := range []string{"sheet", "region"} {
		t.Run(scope, func(t *testing.T) {
			s := scenario(t)
			s.chat = newConversation()
			req := ask(s, 1)
			req["picture"].(object)["ink"].(object)["scope"] = scope
			id := issue(t, s, req, true)["id"].(string)
			sent(t, s)
			s.receipt(id, "claim")
			sent(t, s)
			args := object{"share_id": id, "revision": 1, "read_id": s.active.readID, "points": [][2]int{{0, 0}, {150, 90}}}
			execute(t, s, "propose_ink", args, false)
			execute(t, s, "read_ink", object{"share_id": id}, true)
			execute(t, s, "propose_ink", args, false)
			data := execute(t, s, "read_sheet", object{"share_id": id}, true)["structuredContent"].(object)
			if data["read_id"] != args["read_id"] {
				t.Fatal("missing receipt")
			}
			for key, bad := range (object{"revision": 0, "read_id": token(), "share_id": token(), "keep": true, "stroke_id": 1, "action": "erase", "origin": []int{0, 0}}) {
				old, exists := args[key]
				args[key] = bad
				execute(t, s, "propose_ink", args, false)
				if exists {
					args[key] = old
				} else {
					delete(args, key)
				}
			}
			valid := args["points"]
			tooMany := make([][2]int, 513)
			tooMany[1][0] = 1
			for _, bad := range []any{nil, "text", tooMany, [][]int{}, [][]int{{1, 2}}, [][]int{{1, 2}, {1, 2}},
				[][]int{{-1, 1}, {1, 2}}, [][]int{{1, 2}, {151, 0}}, [][]int{{1, 2}, {3, 91}},
				[][]int{{1, 2}, {1}}, [][]int{{1, 2}, {1, 1, 1}}, [][]float64{{1.1, 2}, {4, 6}},
				[][]any{{nil, 2}, {4, 6}}, [][]any{{3, "4"}, {4, 6}}} {
				args["points"] = bad
				execute(t, s, "propose_ink", args, false)
			}
			s.receipt(id, "queued")
			args["points"] = valid
			execute(t, s, "propose_ink", args, true)
			execute(t, s, "propose_ink", args, true)
			args["points"] = [][]int{{5, 7}, {4, 4}}
			execute(t, s, "propose_ink", args, false)
			out := issue(t, s, object{"op": "poll", "id": id}, true)["proposal"].(object)
			if out["action"] != "draw" || out["revision"] != float64(1) || len(out["points"].([]any)) != 2 ||
				len(out) != 3 || len(s.book.events) != 1 {
				t.Fatal("wrong proposal or unexpected save")
			}
			if issue(t, s, object{"op": "poll", "id": id}, true)["expired"] != true {
				t.Fatal("repeat delivery")
			}
			execute(t, s, "propose_ink", args, false)
		})
	}
}

func TestInkCannotReplaceExistingOrWithdrawnContent(t *testing.T) {
	for _, op := range []string{"manual", "circle", "withdraw", "save", "expire", "close", "replace", "uncertain"} {
		t.Run(op, func(t *testing.T) {
			s := scenario(t)
			s.chat = newConversation()
			req := ask(s, 1)
			if op == "manual" {
				req["op"] = "share"
			}
			if op == "circle" {
				req["picture"].(object)["ink"] = object{"scope": "line", "stroke_id": 1, "revision": 1}
			}
			id := issue(t, s, req, true)["id"].(string)
			if op != "manual" {
				sent(t, s)
				s.receipt(id, "claim")
				sent(t, s)
			}
			execute(t, s, "read_sheet", object{"share_id": id}, true)
			args := object{"share_id": id, "read_id": s.active.readID, "revision": 1, "points": [][2]int{{1, 1}, {2, 3}}}
			switch op {
			case "manual", "circle":
			case "expire":
				s.active.expires = time.Now().Add(-time.Minute)
			case "replace":
				issue(t, s, ask(s, 2), true)
			case "uncertain":
				s.receipt(id, "uncertain")
			default:
				issue(t, s, object{"op": op, "id": id, "event": stroke(1)}, true)
			}
			execute(t, s, "propose_ink", args, false)
		})
	}
}
