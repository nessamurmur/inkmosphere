package main

import (
	"context"
	"encoding/json"
	"net"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func fakeBridge(t *testing.T, devices string) string {
	t.Helper()
	dir := t.TempDir()
	t.Setenv("PATH", dir)
	t.Setenv("HOME", dir)
	t.Setenv("DEVICES", devices)
	const fake = `#!/bin/sh
set -eu
cd "$HOME"
if [ "$*" = "devices -l" ]; then
  printf 'List of devices attached\n%s\n\n' "$DEVICES"
  exit 0
fi
[ "$1 $2" = "-t 17" ]
shift 2
case "$1 $2" in
  'reverse --no-rebind')
    echo "$3" > reverse
    printf '%s' "${4#localfilesystem:}" > path ;;
  'shell -T')
    read -r ticket
    case "$*" in *"$ticket"*) exit 1;; esac
    read -r name < reverse
    case "$*" in *"am start -n dev.inkmosphere.project/dev.inkmosphere.LinkedActivity --es socket ${name#localabstract:} --es ticket "*) ;; *) exit 1;; esac
    printf '%s' "$ticket" > ticket ;;
  'reverse --remove')
    read -r name < reverse
    [ "$name" = "$3" ]
    echo clean > done ;;
  *) exit 1;;
esac
`
	if err := os.WriteFile(filepath.Join(dir, "adb"), []byte(fake), 0700); err != nil {
		t.Fatal(err)
	}
	return dir
}

func TestPhoneNeedsOneAuthorizedTransport(t *testing.T) {
	for _, list := range []string{"", "x offline transport_id:17", "x unauthorized transport_id:17",
		"x device", "x device transport_id:17\ny device transport_id:20"} {
		dir := fakeBridge(t, list)
		if conn, err := connectPhone(t.Context()); conn != nil || err == nil {
			t.Fatal("accepted ambiguous or unavailable device")
		}
		if _, err := os.Stat(filepath.Join(dir, "reverse")); !os.IsNotExist(err) {
			t.Fatal("created a reverse mapping")
		}
	}
}

func TestPhonePairing(t *testing.T) {
	for _, mode := range []string{"accept", "wrong", "cancel"} {
		t.Run(mode, func(t *testing.T) {
			dir := fakeBridge(t, "x device product:test transport_id:17")
			ctx, cancel := context.WithTimeout(t.Context(), 2*time.Second)
			defer cancel()
			paired := make(chan net.Conn, 1)
			go func() {
				conn, _ := connectPhone(ctx)
				paired <- conn
			}()
			var ticket []byte
			for len(ticket) != 64 {
				select {
				case <-ctx.Done():
					t.Fatal("launch timed out")
				case <-paired:
					t.Fatal("launch ended before pairing")
				case <-time.After(time.Millisecond):
					ticket, _ = os.ReadFile(filepath.Join(dir, "ticket"))
				}
			}
			path, _ := os.ReadFile(filepath.Join(dir, "path"))
			app, err := net.Dial("unix", string(path))
			if err != nil {
				t.Fatal(err)
			}
			defer app.Close()
			if mode == "cancel" {
				cancel()
			} else {
				if mode == "wrong" {
					ticket = []byte(strings.Repeat("!", 64))
				}
				if _, err := app.Write(append(ticket, "\n{\"op\":\"open\"}\n"...)); err != nil {
					t.Fatal(err)
				}
			}
			conn := <-paired
			cancel()
			if _, err := os.Stat(filepath.Join(dir, "done")); err != nil {
				t.Fatal("reverse mapping left behind")
			}
			if _, err := os.Stat(string(path)); !os.IsNotExist(err) {
				t.Fatal("local listener left behind")
			}
			if mode != "accept" {
				if conn != nil {
					conn.Close()
					t.Fatal("accepted unauthorized peer")
				}
				return
			}
			if conn == nil {
				t.Fatal("paired device rejected")
			}
			defer conn.Close()
			s := scenario(t)
			s.key = ""
			s.chat = newConversation()
			stopped := make(chan struct{})
			s.stop = func() { close(stopped) }
			issue(t, s, object{"op": "open"}, false)
			go s.servePhone(conn)
			app.SetDeadline(time.Now().Add(time.Second))
			in, out := json.NewDecoder(app), json.NewEncoder(app)
			var opened struct {
				Tab       string
				Connected bool
				Events    []event
			}
			if in.Decode(&opened) != nil || opened.Tab == "" || !opened.Connected || len(opened.Events) != 1 {
				t.Fatal("lost first frame or wrong sheet")
			}
			emptyPipe(t, s)
			request := ask(s, 1)
			request["tab"] = opened.Tab
			for i := range 2 {
				var reply object
				if out.Encode(request) != nil || in.Decode(&reply) != nil || (reply["error"] == nil) != (i == 0) {
					t.Fatal("expected one accepted request and one rejected repeat")
				}
			}
			offer := sent(t, s)
			app.Close()
			select {
			case <-stopped:
			case <-time.After(time.Second):
				t.Fatal("launcher stayed connected")
			}
			s.receipt(offer["id"].(string), "claim")
			emptyPipe(t, s)
		})
	}
}
