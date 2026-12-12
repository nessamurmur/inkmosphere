package main

import (
	"bytes"
	"encoding/json"
	"net/http/httptest"
	"path/filepath"
	"testing"
	"time"
)

func scenario(t *testing.T) *server {
	t.Helper()
	j, err := openJournal(filepath.Join(t.TempDir(), "page.paper"))
	if err != nil {
		t.Fatal(err)
	}
	if err = j.append(stroke(0)); err != nil {
		t.Fatal(err)
	}
	return &server{key: token(), tab: token(), book: j}
}
func issue(t *testing.T, s *server, command object, ok bool) object {
	t.Helper()
	body, code := pageRequest(s, command)
	if body == nil || (code == 200) != ok {
		t.Fatal("unexpected page response", code)
	}
	return body
}
func pageRequest(s *server, command object) (object, int) {
	if command["tab"] == nil {
		command["tab"] = s.tab
	}
	raw, _ := json.Marshal(command)
	r := httptest.NewRequest("POST", origin+"/paper", bytes.NewReader(raw))
	r.Header.Set("Origin", origin)
	r.Header.Set("Content-Type", "application/json")
	r.Header.Set("X-Inkmosphere", s.key)
	out := httptest.NewRecorder()
	s.ServeHTTP(out, r)
	var body object
	if json.Unmarshal(out.Body.Bytes(), &body) != nil {
		return nil, out.Code
	}
	return body, out.Code
}
func execute(t *testing.T, s *server, tool string, args object, ok bool) object {
	t.Helper()
	raw, _ := json.Marshal(object{"name": tool, "arguments": args})
	var req toolRequest
	if err := json.Unmarshal(raw, &req); err != nil {
		t.Fatal(err)
	}
	body := s.tool(req)
	if body["isError"] != !ok {
		t.Fatal("unexpected result for", tool)
	}
	if !ok && len(body["content"].([]object)) != 1 {
		t.Fatal("failure returned an image")
	}
	return body
}
func lineShare(t *testing.T, s *server) string {
	return issue(t, s, object{"op": "share", "picture": object{"png": "test", "ink": object{"scope": "line", "revision": 1, "stroke_id": 1}}}, true)["id"].(string)
}
func TestOnlyExactReadMayProposeAndNeverCommit(t *testing.T) {
	s := scenario(t)
	id := lineShare(t, s)
	args := object{"share_id": id, "read_id": s.active.readID, "action": "animate_arrow_right", "revision": 1, "stroke_id": 1}
	execute(t, s, "propose_edit", args, false)
	execute(t, s, "read_ink", object{"share_id": id}, false)
	execute(t, s, "read_sheet", object{"share_id": token()}, false)
	execute(t, s, "read_sheet", object{"share_id": id}, true)
	for field, bad := range (object{"share_id": token(), "read_id": token(), "revision": 2, "stroke_id": 2, "action": "keep", "keep": true}) {
		old, exists := args[field]
		args[field] = bad
		execute(t, s, "propose_edit", args, false)
		if exists {
			args[field] = old
		} else {
			delete(args, field)
		}
	}
	execute(t, s, "propose_edit", args, true)
	execute(t, s, "propose_edit", args, true)
	args["action"] = "animate_left_to_right"
	execute(t, s, "propose_edit", args, false)
	result := issue(t, s, object{"op": "poll", "id": id}, true)
	if result["proposal"].(object)["action"] != "animate_arrow_right" || len(s.book.events) != 1 {
		t.Fatal("unexpected proposal or save")
	}
	execute(t, s, "read_sheet", object{"share_id": id}, false)
	if issue(t, s, object{"op": "poll", "id": id}, true)["expired"] != true {
		t.Fatal("proposal delivered twice")
	}
}
func TestWithdrawalEditExpiryAndReplacementRevokeOldShares(t *testing.T) {
	for _, op := range []string{"withdraw", "close", "open", "save", "timeout", "retry"} {
		t.Run(op, func(t *testing.T) {
			s := scenario(t)
			id := lineShare(t, s)
			execute(t, s, "read_sheet", object{"share_id": id}, true)
			args := object{"share_id": id, "read_id": s.active.readID, "action": "animate_arrow_right", "revision": 1, "stroke_id": 1}
			switch op {
			case "timeout":
				s.active.expires = time.Now().Add(-time.Second)
			case "retry":
				next := lineShare(t, s)
				issue(t, s, object{"op": "withdraw", "id": id}, true)
				execute(t, s, "read_sheet", object{"share_id": next}, true)
			case "save":
				issue(t, s, object{"op": "save", "event": stroke(1)}, true)
			default:
				issue(t, s, object{"op": op, "id": id}, true)
			}
			execute(t, s, "propose_edit", args, false)
			execute(t, s, "read_sheet", object{"share_id": id}, false)
		})
	}
}
func TestNoToolCanReadTheJournalOrWidenARegion(t *testing.T) {
	s := scenario(t)
	data := object{"scope": "region", "revision": 1, "size": []int{10, 10}, "strokes": []int{1}}
	id := issue(t, s, object{"op": "share", "picture": object{"png": "cropped", "ink": data, "voice": "test"}}, true)["id"]
	execute(t, s, "read_sheet", object{"share_id": id, "scope": "sheet"}, false)
	execute(t, s, "propose_edit", object{"share_id": id}, false)
	execute(t, s, "journal", object{"share_id": id}, false)
	r := execute(t, s, "read_sheet", object{"share_id": id}, true)
	if r["structuredContent"].(object)["voice_note"] != "test" {
		t.Fatal("voice missing")
	}
	a := execute(t, s, "read_ink", object{"share_id": id}, true)
	raw, _ := json.Marshal(a)
	if bytes.Contains(raw, []byte(s.book.events[0].ID)) || bytes.Contains(raw, []byte("voice")) {
		t.Fatal("scope leak")
	}
	data["revision"] = 2
	issue(t, s, object{"op": "share", "picture": object{"png": "stale", "ink": data}}, false)
}
func TestWrongOriginTabOrHostRejected(t *testing.T) {
	s := scenario(t)
	old := s.tab
	issue(t, s, object{"op": "open"}, true)
	issue(t, s, object{"op": "save", "tab": old, "event": stroke(1)}, false)
	for _, how := range []string{"host", "origin", "key", "browserTool", "crossSiteTool"} {
		r := httptest.NewRequest("POST", origin+"/paper", bytes.NewReader([]byte(`{"op":"open"}`)))
		r.Header.Set("Origin", origin)
		r.Header.Set("Content-Type", "application/json")
		r.Header.Set("X-Inkmosphere", s.key)
		switch how {
		case "host":
			r.Host = "other.invalid"
		case "origin":
			r.Header.Set("Origin", "https://other.invalid")
		case "key":
			r.Header.Del("X-Inkmosphere")
		case "browserTool":
			r.URL.Path = "/tool"
		case "crossSiteTool":
			r.URL.Path = "/tool"
			r.Header.Del("Origin")
			r.Header.Set("Sec-Fetch-Site", "cross-site")
		}
		w := httptest.NewRecorder()
		s.ServeHTTP(w, r)
		if w.Code < 400 {
			t.Fatal(how)
		}
	}
}
func TestAgentCannotDiscoverOpenPages(t *testing.T) {
	response := rpc([]byte(`{"id":1,"method":"tools/list"}`))
	list := response["result"].(object)["tools"].([]object)
	if len(list) != 5 {
		t.Fatal("unexpected tool count")
	}
	for _, tool := range list {
		fields := tool["inputSchema"].(object)["required"].([]string)
		if fields[0] != "share_id" {
			t.Fatal("missing explicit share")
		}
	}
	if rpc([]byte(`{"method":"notifications/initialized"}`)) != nil {
		t.Fatal("unexpected notification reply")
	}
}
