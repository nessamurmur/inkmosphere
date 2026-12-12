package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"hash/crc32"
	"os"
	"strconv"
)

// Same record framing as the native and mobile journals. The browser validates
// the entire event sequence in the shared Rust engine before accepting input.
const header = "Digital Paper 1\t"

type event struct {
	ID     string          `json:"id"`
	Base   int             `json:"base"`
	Change json.RawMessage `json:"change"`
}
type journal struct {
	path   string
	events []event
	seen   map[string]bool
	failed bool
}

func openJournal(path string) (*journal, error) {
	j := &journal{path: path, events: []event{}, seen: make(map[string]bool)}
	b, err := os.ReadFile(path)
	if os.IsNotExist(err) {
		return j, nil
	}
	if err != nil {
		return nil, err
	}
	if len(b) == 0 {
		return j, nil
	}
	if len(b) < len(header) && bytes.HasPrefix([]byte(header), b) {
		// A crash in the first write can precede the first complete header.
		return j, os.Truncate(path, 0)
	}
	if !bytes.HasPrefix(b, []byte(header)) {
		return nil, errors.New("invalid paper header")
	}
	valid := len(header)
	for valid < len(b) {
		tail := b[valid:]
		row, _, complete := bytes.Cut(tail, []byte("\n"))
		if len(row) >= 1<<20 {
			return nil, errors.New("oversize record")
		}
		if !complete {
			if err = os.Truncate(path, int64(valid)); err != nil {
				return nil, err
			}
			break
		}
		sum, data, ok := bytes.Cut(row, []byte("\t"))
		var item event
		if !ok || string(sum) != strconv.FormatUint(uint64(crc32.ChecksumIEEE(data)), 10) ||
			json.Unmarshal(data, &item) != nil || item.Base != len(j.events) || item.ID == "" || j.seen[item.ID] {
			return nil, errors.New("damaged sheet record")
		}
		j.events = append(j.events, item)
		j.seen[item.ID] = true
		valid += len(row) + 1
	}
	return j, nil
}

func (j *journal) append(item event) error {
	if j.failed {
		return errors.New("reopen after a failed write")
	}
	if item.Base >= 0 && item.Base < len(j.events) {
		old := j.events[item.Base]
		if item.ID == old.ID && bytes.Equal(item.Change, old.Change) {
			return nil
		}
	}
	if j.seen[item.ID] {
		return errors.New("edit id already used")
	}
	if item.ID == "" || len(item.ID) > 64 || item.Base != len(j.events) || len(item.Change) == 0 {
		return errors.New("stale edit")
	}
	data, err := json.Marshal(item)
	if err != nil {
		return err
	}
	line := fmt.Sprintf("%d\t%s\n", crc32.ChecksumIEEE(data), data)
	if len(line) >= 1<<20 {
		return errors.New("record too large")
	}
	f, err := os.OpenFile(j.path, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0600)
	if err != nil {
		return err
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil {
		return err
	}
	if info.Size() == 0 {
		line = header + line
	}
	j.failed = true
	if _, err = f.WriteString(line); err != nil {
		return err
	}
	if err = f.Sync(); err != nil {
		return err
	}
	j.events = append(j.events, item)
	j.seen[item.ID] = true
	j.failed = false
	return nil
}
