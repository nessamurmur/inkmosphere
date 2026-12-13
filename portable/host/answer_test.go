package main

import (
	"context"
	"strings"
	"testing"
	"time"
)

const question = "Should retries run in the API or in the worker?"

func submitted(t *testing.T) (*server, string) {
	t.Helper()
	s := scenario(t)
	s.chat = newConversation()
	id := issue(t, s, ask(s, 1), true)["id"].(string)
	sent(t, s)
	s.receipt(id, "claim")
	sent(t, s)
	s.receipt(id, "queued")
	return s, id
}
func respond(id, read string) object {
	return object{"share_id": id, "revision": 1, "read_id": read, "text": question}
}

func TestReplyNeedsTheCurrentReadAndNeverEditsOrReopensARequest(t *testing.T) {
	s, id := submitted(t)
	req := object{"share_id": id}
	check := object{"op": "listen", "id": id, "device": true}
	issue(t, s, check, false)
	execute(t, s, "reply_on_paper", respond(id, s.active.readID), false)
	read := execute(t, s, "read_sheet", req, true)["structuredContent"].(object)["read_id"].(string)
	for key, value := range (object{"read_id": "foreign", "share_id": "foreign", "revision": 2, "keep": true, "points": []int{1, 2}}) {
		bad := respond(id, read)
		bad[key] = value
		execute(t, s, "reply_on_paper", bad, false)
	}
	for _, bad := range []any{nil, 123, "  ", "..", "first\nnext", "caption\u202Esecret", "<audio src='remote'/>", strings.Repeat("i", 241)} {
		args := respond(id, read)
		args["text"] = bad
		execute(t, s, "reply_on_paper", args, false)
	}
	issue(t, s, check, false)
	execute(t, s, "reply_on_paper", respond(id, read), true)
	execute(t, s, "reply_on_paper", respond(id, read), true)
	other := respond(id, read)
	other["text"] = "Here is a different answer."
	execute(t, s, "reply_on_paper", other, false)
	execute(t, s, "read_sheet", req, false)
	execute(t, s, "propose_ink", object{"share_id": id, "revision": 1, "read_id": read, "points": [][]int{{0, 0}, {9, 9}}}, false)
	poll := issue(t, s, object{"op": "poll", "id": id}, true)
	if len(poll) != 1 || poll["answer"] != true {
		t.Fatal("poll should only report availability")
	}
	issue(t, s, object{"op": "listen", "id": "other", "device": true}, false)
	issue(t, s, object{"op": "listen", "tab": "other", "id": id, "device": true}, false)
	for range 2 {
		if got := issue(t, s, check, true); got["text"] != question || len(got) != 1 {
			t.Fatal("missing answer")
		}
	}
	if len(s.book.events) != 1 || s.active.proposal != nil {
		t.Fatal("a reply caused a change")
	}
	emptyPipe(t, s)
	issue(t, s, object{"op": "withdraw", "id": id}, true)
	issue(t, s, check, false)
}

func TestAnswerRevocation(t *testing.T) {
	for _, what := range []string{"expired", "new request", "edit", "new tab", "closed", "unconfirmed", "uncertain", "unavailable"} {
		t.Run(what, func(t *testing.T) {
			s, id := submitted(t)
			s.active.delivery = "sending"
			execute(t, s, "read_sheet", object{"share_id": id}, true)
			execute(t, s, "reply_on_paper", respond(id, s.active.readID), true)
			listen := object{"op": "listen", "id": id, "device": true}
			issue(t, s, listen, false)
			if what == "unconfirmed" {
				return
			}
			if what == "uncertain" || what == "unavailable" {
				s.receipt(id, what)
				if got := issue(t, s, object{"op": "poll", "id": id}, true); got["delivery"] != what || len(got) != 1 {
					t.Fatal("failed delivery offered playback")
				}
			} else {
				s.receipt(id, "queued")
				issue(t, s, listen, true)
				switch what {
				case "expired":
					s.active.expires = time.Now().Add(-time.Second)
				case "new request":
					issue(t, s, ask(s, 2), true)
				case "edit":
					issue(t, s, object{"op": "save", "event": stroke(1)}, true)
				case "new tab":
					issue(t, s, object{"op": "open"}, true)
				case "closed":
					issue(t, s, object{"op": "close"}, true)
				}
			}
			issue(t, s, listen, false)
		})
	}
}

func TestReplyRenderingCanBeRevokedInFlight(t *testing.T) {
	s, id := submitted(t)
	s.voice = &hostVoice{}
	execute(t, s, "read_sheet", object{"share_id": id}, true)
	execute(t, s, "reply_on_paper", respond(id, s.active.readID), true)
	started, release := make(chan string, 1), make(chan struct{})
	done := make(chan error, 1)
	s.Lock()
	work, err := s.listen(id, false)
	s.Unlock()
	if err != nil {
		t.Fatal(err)
	}
	go func() {
		s.Lock()
		defer s.Unlock()
		_, err := s.renderAnswer(t.Context(), work.(speechJob), func(ctx context.Context, text string) ([]byte, error) {
			started <- text
			select {
			case <-release:
				return []byte{1, 2}, nil
			case <-ctx.Done():
				return nil, ctx.Err()
			}
		})
		done <- err
	}()
	if text := <-started; text != question {
		t.Fatal("wrong input")
	}
	issue(t, s, object{"op": "listen", "id": id}, false)
	issue(t, s, object{"op": "withdraw", "id": id}, true)
	close(release)
	if err := <-done; err != noAnswer {
		t.Fatal("late speech escaped", err)
	}
	emptyPipe(t, s)
}
