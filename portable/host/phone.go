package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/rand"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

// A serial can survive a reconnect. Pin this transport through cleanup.
func phoneTransport(list string) string {
	header, devices, _ := strings.Cut(list, "\n")
	devices = strings.TrimSpace(devices)
	fields := strings.Fields(devices)
	if strings.TrimSpace(header) != "List of devices attached" || strings.ContainsAny(devices, "\r\n") ||
		len(fields) < 3 || fields[1] != "device" {
		return ""
	}
	id, ok := strings.CutPrefix(fields[len(fields)-1], "transport_id:")
	if n, err := strconv.ParseUint(id, 10, 64); !ok || err != nil || n == 0 {
		return ""
	}
	return id
}

func connectPhone(ctx context.Context) (net.Conn, error) {
	ctx, cancel := context.WithTimeout(ctx, 8*time.Second)
	defer cancel()
	list, err := exec.CommandContext(ctx, "adb", "devices", "-l").Output()
	id := phoneTransport(string(list))
	if err != nil || id == "" {
		return nil, errors.New("connect exactly one authorized Android device with adb")
	}
	adb := func(ctx context.Context, args ...string) *exec.Cmd {
		return exec.CommandContext(ctx, "adb", append([]string{"-t", id}, args...)...)
	}
	dir, err := os.MkdirTemp("", "ink-")
	if err != nil {
		return nil, err
	}
	defer os.Remove(dir)
	path := filepath.Join(dir, "paper")
	listener, err := net.Listen("unix", path)
	if err != nil {
		return nil, err
	}
	defer listener.Close()
	stop := context.AfterFunc(ctx, func() { listener.Close() })
	defer stop()

	var random [48]byte
	rand.Read(random[:])
	name := "inkmosphere-" + hex.EncodeToString(random[:16])
	socket := "localabstract:" + name
	ticket := hex.EncodeToString(random[16:]) + "\n"
	// The tunnel only needs to accept one connection. Remove it even on
	// cancellation, when adb may have already installed the mapping.
	defer func() {
		cleanup, done := context.WithTimeout(context.Background(), time.Second)
		defer done()
		_ = adb(cleanup, "reverse", "--remove", socket).Run()
	}()
	if adb(ctx, "reverse", "--no-rebind", socket, "localfilesystem:"+path).Run() != nil {
		return nil, errors.New("could not link the Android device")
	}
	start := adb(ctx, "shell", "-T", "read -r ticket && am start -n dev.inkmosphere.project/dev.inkmosphere.LinkedActivity --es socket "+name+" --es ticket \"$ticket\"")
	start.Stdin = strings.NewReader(ticket)
	if start.Run() != nil {
		return nil, errors.New("open Inkmosphere on the paired Android device")
	}

	conn, err := listener.Accept()
	if err != nil {
		return nil, errors.New("Android did not connect in time")
	}
	cancelRead := context.AfterFunc(ctx, func() { conn.Close() })
	proof := make([]byte, len(ticket))
	_, err = io.ReadFull(conn, proof)
	if !cancelRead() || ctx.Err() != nil || err != nil || subtle.ConstantTimeCompare(proof, []byte(ticket)) != 1 {
		conn.Close()
		return nil, errors.New("Android pairing failed")
	}
	return conn, nil
}

func (s *server) servePhone(conn net.Conn) {
	defer func() {
		s.Lock()
		s.active = nil
		s.tab = ""
		s.Unlock()
		s.stop()
	}()
	in := bufio.NewScanner(conn)
	in.Buffer(nil, maxBody)
	out := json.NewEncoder(conn)
	for in.Scan() {
		s.Lock()
		result, err := s.paper(context.Background(), bytes.NewReader(in.Bytes()))
		s.Unlock()
		if err != nil {
			result = object{"error": err.Error()}
		}
		if out.Encode(result) != nil {
			return
		}
	}
}
