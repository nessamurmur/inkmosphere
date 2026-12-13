package main

import (
	"bytes"
	"context"
	"encoding/base64"
	"encoding/binary"
	"encoding/json"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"os"
	"path/filepath"
	"reflect"
	"testing"
)

func voiceFile(t *testing.T) string {
	t.Helper()
	dir := t.TempDir()
	for _, key := range []string{"HOME", "XDG_CONFIG_HOME", "AppData"} {
		t.Setenv(key, dir)
	}
	root, err := os.UserConfigDir()
	if err != nil {
		t.Fatal(err)
	}
	return filepath.Join(root, "Inkmosphere", "voice.json")
}

func TestVoiceRequiresLocalConfiguration(t *testing.T) {
	path := voiceFile(t)
	if readVoice() != nil {
		t.Fatal("enabled without configuration")
	}
	for _, bad := range []object{
		{}, {"model": "x", "address": "name:1"},
		{"address": netip.AddrPortFrom(netip.IPv6Loopback(), 1)},
		{"model": "x", "address": netip.AddrPortFrom(netip.IPv6Loopback(), 0)},
		{"model": "x", "address": netip.AddrPortFrom(netip.IPv4Unspecified(), 1)},
		{"model": "x", "address": netip.AddrPortFrom(netip.IPv6Loopback().Next(), 1)},
	} {
		data, _ := json.Marshal(bad)
		putSetupFile(t, path, string(data))
		if readVoice() != nil {
			t.Fatal("accepted invalid voice configuration")
		}
	}
}

func voiceWAV(rate, samples int) []byte {
	out := new(bytes.Buffer)
	out.WriteString("RIFF")
	binary.Write(out, binary.LittleEndian, uint32(36+2*samples))
	out.WriteString("WAVEfmt ")
	binary.Write(out, binary.LittleEndian, uint32(16))
	binary.Write(out, binary.LittleEndian, []uint16{1, 1})
	binary.Write(out, binary.LittleEndian, []uint32{uint32(rate), uint32(2 * rate)})
	binary.Write(out, binary.LittleEndian, []uint16{2, 16})
	out.WriteString("data")
	binary.Write(out, binary.LittleEndian, uint32(2*samples))
	return append(out.Bytes(), make([]byte, 2*samples)...)
}

func TestVoiceRequestsOnlyTheReply(t *testing.T) {
	path := voiceFile(t)
	for _, tc := range []struct {
		model string
		extra object
		rate  int
	}{
		{"kokoro", object{"voice": "af_heart"}, 24000},
		{"ming", object{"options": object{"template_name": "ip", "voice_id": "UK_Charlotte"}}, 44100},
	} {
		t.Run(tc.model, func(t *testing.T) {
			wave := voiceWAV(tc.rate, tc.rate)
			want := object{"input": question, "model": tc.model, "response_format": "wav"}
			for k, v := range tc.extra {
				want[k] = v
			}
			srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				var got object
				if r.Method != "POST" || r.RequestURI != "/v1/audio/speech" || r.Header.Get("Content-Type") != "application/json" ||
					json.NewDecoder(r.Body).Decode(&got) != nil || !reflect.DeepEqual(got, want) {
					t.Error("unexpected speech request")
				}
				w.Header().Set("Content-Type", "audio/wav")
				w.Write(wave)
			}))
			defer srv.Close()
			config := tc.extra
			config["address"] = srv.Listener.Addr().String()
			config["model"] = tc.model
			b, _ := json.Marshal(config)
			putSetupFile(t, path, string(b))
			voice := readVoice()
			if voice == nil {
				t.Fatal("missing configured voice")
			}
			got, err := voice.speak(t.Context(), question)
			if err != nil || !bytes.Equal(got, wave) {
				t.Fatal("missing audio", err)
			}
			if _, err := voice.speak(t.Context(), "<audio>"); err == nil {
				t.Fatal("non-plain reply reached speech service")
			}
		})
	}
}

func TestVoiceRejectsUnexpectedResponses(t *testing.T) {
	proxy := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		t.Error("speech escaped to a proxy or redirect")
	}))
	defer proxy.Close()
	t.Setenv("HTTP_PROXY", proxy.URL)
	wave := voiceWAV(24000, 240)
	stereo := bytes.Clone(wave)
	stereo[22] = 2
	for _, tc := range []struct {
		name string
		body []byte
	}{
		{"redirect", nil}, {"cancel", wave}, {"error", wave}, {"not audio", []byte("unavailable")},
		{"truncated", wave[:len(wave)-1]}, {"stereo", stereo}, {"empty", voiceWAV(24000, 0)},
		{"long", voiceWAV(8000, 31*8000)}, {"oversized", voiceWAV(48000, 31*48000)},
	} {
		t.Run(tc.name, func(t *testing.T) {
			ctx, cancel := context.WithCancel(t.Context())
			defer cancel()
			srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				switch tc.name {
				case "redirect":
					http.Redirect(w, r, proxy.URL, http.StatusTemporaryRedirect)
				case "cancel":
					cancel()
				case "error":
					w.WriteHeader(http.StatusBadRequest)
				}
				w.Write(tc.body)
			}))
			defer srv.Close()
			v := hostVoice{Address: srv.Listener.Addr().(*net.TCPAddr).AddrPort(), Model: "kokoro"}
			if got, err := v.speak(ctx, question); err != noSpeaker || got != nil {
				t.Fatal("accepted unusable audio or exposed a server error")
			}
		})
	}
}

func TestOnlyListeningToACurrentReplyUsesTheVoiceServer(t *testing.T) {
	clip := voiceWAV(24000, 240)
	requests := make(chan string, 4)
	speech := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct{ Input string }
		json.NewDecoder(r.Body).Decode(&body)
		requests <- body.Input
		w.Write(clip)
	}))
	defer speech.Close()
	s, id := submitted(t)
	s.voice = &hostVoice{Address: speech.Listener.Addr().(*net.TCPAddr).AddrPort(), Model: "kokoro"}
	execute(t, s, "read_sheet", object{"share_id": id}, true)
	execute(t, s, "reply_on_paper", respond(id, s.active.readID), true)
	issue(t, s, object{"op": "poll", "id": id}, true)
	issue(t, s, object{"op": "listen", "id": "wrong"}, false)
	issue(t, s, object{"op": "listen", "id": id, "device": true}, true)
	if len(requests) != 0 {
		t.Fatal("unsolicited playback")
	}
	listen := object{"op": "listen", "id": id, "text": "untrusted"}
	got := issue(t, s, listen, true)
	if len(requests) != 1 || <-requests != question || len(got) != 1 || got["wav"] != base64.StdEncoding.EncodeToString(clip) {
		t.Fatal("did not render exactly the offered answer")
	}
	speech.Close()
	if got := issue(t, s, listen, true); len(got) != 1 || got["text"] != question {
		t.Fatal("unavailable host voice prevented on-device playback")
	}
	issue(t, s, object{"op": "withdraw", "id": id}, true)
	issue(t, s, listen, false)
	emptyPipe(t, s)
}
