package main

import (
	"bytes"
	"context"
	"encoding/binary"
	"encoding/json"
	"io"
	"net"
	"net/http"
	"net/netip"
	"os"
	"path/filepath"
	"strings"
)

// Only the user's local configuration chooses a renderer. Neither the
// conversation nor the paper can supply a destination or model options.
type hostVoice struct {
	Address netip.AddrPort    `json:"address"`
	Model   string            `json:"model"`
	Voice   string            `json:"voice"`
	Options map[string]string `json:"options"`
}

func readVoice() *hostVoice {
	root, err := os.UserConfigDir()
	if err != nil {
		return nil
	}
	data, err := os.ReadFile(filepath.Join(root, "Inkmosphere", "voice.json"))
	var v hostVoice
	if err != nil || json.Unmarshal(data, &v) != nil || strings.TrimSpace(v.Model) == "" || !v.local() {
		return nil
	}
	return &v
}

func (v *hostVoice) local() bool {
	ip := v.Address.Addr()
	if v.Address.Port() == 0 || !ip.IsValid() || ip.Zone() != "" || ip.IsUnspecified() || ip.IsMulticast() {
		return false
	}
	if ip.IsLoopback() {
		return true
	}
	addrs, err := net.InterfaceAddrs()
	if err != nil {
		return false
	}
	for _, addr := range addrs {
		if n, ok := addr.(*net.IPNet); ok && n.IP.Equal(ip.AsSlice()) {
			return true
		}
	}
	return false
}

func (v *hostVoice) speak(ctx context.Context, text string) ([]byte, error) {
	if !plainAnswer(text) || !v.local() {
		return nil, noSpeaker
	}
	body := object{"model": v.Model, "input": text, "response_format": "wav"}
	if v.Voice != "" {
		body["voice"] = v.Voice
	}
	if len(v.Options) != 0 {
		body["options"] = v.Options
	}
	data, _ := json.Marshal(body)
	req, err := http.NewRequestWithContext(ctx, http.MethodPost,
		"http://"+v.Address.String()+"/v1/audio/speech", bytes.NewReader(data))
	if err != nil {
		return nil, noSpeaker
	}
	req.Header.Set("Content-Type", "application/json")
	// Bind to the destination itself in case the interface has disappeared.
	// A single direct RoundTrip cannot use environment proxies or follow redirects.
	dialer := net.Dialer{LocalAddr: &net.TCPAddr{IP: v.Address.Addr().AsSlice()}}
	transport := http.Transport{DialContext: dialer.DialContext, DisableKeepAlives: true, DisableCompression: true}
	res, err := transport.RoundTrip(req)
	if err != nil {
		return nil, noSpeaker
	}
	defer res.Body.Close()
	if res.StatusCode != http.StatusOK {
		return nil, noSpeaker
	}
	sound, err := io.ReadAll(io.LimitReader(res.Body, 44+30*48000*2+1))
	if err != nil || ctx.Err() != nil || !validVoiceWAV(sound) {
		return nil, noSpeaker
	}
	return sound, nil
}

// audio.cpp returns a 44-byte WAV header followed by mono PCM16 samples.
func validVoiceWAV(w []byte) bool {
	if len(w) <= 44 || len(w)%2 != 0 || string(w[:4]) != "RIFF" || string(w[8:16]) != "WAVEfmt " || string(w[36:40]) != "data" {
		return false
	}
	le := binary.LittleEndian
	rate, size := le.Uint32(w[24:]), uint32(len(w)-44)
	return le.Uint32(w[4:]) == size+36 && le.Uint32(w[16:]) == 16 &&
		le.Uint16(w[20:]) == 1 && le.Uint16(w[22:]) == 1 && le.Uint16(w[34:]) == 16 &&
		le.Uint16(w[32:]) == 2 && le.Uint32(w[28:]) == 2*rate &&
		rate >= 8000 && rate <= 48000 && le.Uint32(w[40:]) == size && size <= 30*rate*2
}
