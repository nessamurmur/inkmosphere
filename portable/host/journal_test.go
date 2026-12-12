package main

import (
	"bytes"
	"crypto/rand"
	"encoding/json"
	"fmt"
	"hash/crc32"
	"os"
	"path/filepath"
	"testing"
)

func stroke(base int) event {
	return event{rand.Text(), base, json.RawMessage(`{"kind":"draw","points":[[-1,3],[4,5]]}`)}
}

func TestLateStrokeAfterUndoAndReopen(t *testing.T) {
	file := filepath.Join(t.TempDir(), "drawing.paper")
	j, err := openJournal(file)
	if err != nil {
		t.Fatal(err)
	}
	other, line := stroke(0), stroke(1)
	undo := event{rand.Text(), 2, json.RawMessage(`{"kind":"undo_ink","edit":2}`)}
	for _, edit := range []event{other, line, undo} {
		if err = j.append(edit); err != nil {
			t.Fatal(err)
		}
	}
	before, err := os.ReadFile(file)
	if err != nil {
		t.Fatal(err)
	}
	reopened, err := openJournal(file)
	if err != nil {
		t.Fatal(err)
	}
	// The acknowledgement went missing before Undo. A retry still names
	// the old position. Giving that ID a new position would break replay.
	if err = reopened.append(line); err != nil {
		t.Fatal("exact retry failed", err)
	}
	moved := line
	moved.Base = 3
	if reopened.append(moved) == nil {
		t.Fatal("late stroke was appended again after Undo")
	}
	after, err := os.ReadFile(file)
	if err != nil || !bytes.Equal(before, after) || len(reopened.events) != 3 {
		t.Fatal("retries changed the saved drawing")
	}
	// A genuinely new edit may still use the next revision.
	if err = reopened.append(stroke(3)); err != nil {
		t.Fatal("lost the ability to draw", err)
	}
}

func TestRebasedIDIsAConflictEvenAfterRestart(t *testing.T) {
	file := filepath.Join(t.TempDir(), "drawing.paper")
	j, err := openJournal(file)
	if err != nil {
		t.Fatal(err)
	}
	first := stroke(0)
	if err = j.append(first); err != nil {
		t.Fatal(err)
	}
	before, err := os.ReadFile(file)
	if err != nil {
		t.Fatal(err)
	}
	rebased := first
	rebased.Base++
	for range 2 {
		if j.append(rebased) == nil {
			t.Fatal("same id at new revision was appended")
		}
		if err = j.append(first); err != nil {
			t.Fatal("exact retry should still work", err)
		}
		j, err = openJournal(file)
		if err != nil || len(j.events) != 1 {
			t.Fatal("conflict modified history")
		}
	}
	got, err := os.ReadFile(file)
	if err != nil || !bytes.Equal(before, got) {
		t.Fatal("conflict modified journal bytes")
	}
	// A valid checksum cannot make a repeated id safe to replay.
	data, err := json.Marshal(rebased)
	if err != nil {
		t.Fatal(err)
	}
	bad := fmt.Appendf(before, "%d\t%s\n", crc32.ChecksumIEEE(data), data)
	if err = os.WriteFile(file, bad, 0600); err != nil {
		t.Fatal(err)
	}
	if _, err = openJournal(file); err == nil {
		t.Fatal("reopened conflicting history")
	}
}

func TestRestartRetryAndTornTail(t *testing.T) {
	dir := t.TempDir()
	file := filepath.Join(dir, "drawing.paper")
	j, err := openJournal(file)
	if err != nil {
		t.Fatal(err)
	}
	line := stroke(0)
	if err = j.append(line); err != nil {
		t.Fatal(err)
	}
	before, err := os.ReadFile(file)
	if err != nil {
		t.Fatal(err)
	}
	for i := 0; i <= len(before); i++ {
		if err = os.WriteFile(file, before[:i], 0600); err != nil {
			t.Fatal(err)
		}
		next, err := openJournal(file)
		if err != nil || next.append(line) != nil {
			t.Fatalf("cut %d: could not recover the first stroke", i)
		}
		got, err := os.ReadFile(file)
		if err != nil || !bytes.Equal(got, before) {
			t.Fatalf("cut %d: duplicated first stroke", i)
		}
	}
	keep := event{rand.Text(), 1, json.RawMessage(`{"kind":"animate_arrow_right","stroke_id":1}`)}
	if err = j.append(keep); err != nil {
		t.Fatal(err)
	}
	full, err := os.ReadFile(file)
	if err != nil {
		t.Fatal(err)
	}
	// Interrupt the append at every possible byte, including after sync but before ack.
	for i := len(before); i <= len(full); i++ {
		if err = os.WriteFile(file, full[:i], 0600); err != nil {
			t.Fatal(err)
		}
		next, err := openJournal(file)
		if err != nil {
			t.Fatal(err)
		}
		if err = next.append(keep); err != nil {
			t.Fatal(i, err)
		}
		got, err := os.ReadFile(file)
		if err != nil || !bytes.Equal(got, full) || len(next.events) != 2 {
			t.Fatalf("cut %d: retry changed journal", i)
		}
		if next.append(stroke(1)) == nil {
			t.Fatal("stale accepted")
		}
	}
}
func TestCorruptionFailsClosed(t *testing.T) {
	file := filepath.Join(t.TempDir(), "drawing.paper")
	j, err := openJournal(file)
	if err != nil {
		t.Fatal(err)
	}
	if err = j.append(stroke(0)); err != nil {
		t.Fatal(err)
	}
	data, err := os.ReadFile(file)
	if err != nil {
		t.Fatal(err)
	}
	data[len(data)-5] ^= 1
	if err = os.WriteFile(file, data, 0600); err != nil {
		t.Fatal(err)
	}
	if _, err = openJournal(file); err == nil {
		t.Fatal("corrupt complete record accepted")
	}
	same, err := os.ReadFile(file)
	if err != nil || !bytes.Equal(data, same) {
		t.Fatal("repaired corruption without consent")
	}
}
