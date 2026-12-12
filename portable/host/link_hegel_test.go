//go:build hegel

package main

import (
	"bytes"
	"os"
	"path/filepath"
	"testing"

	"hegel.dev/go/hegel"
)

func TestHegelInstallOwnership(t *testing.T) {
	type decision struct {
		From, Action, To string
		Allowed          bool
	}
	var rows []decision
	loadReference(t, "link_laws", `Rules = [begin
        {To, Allowed} = link_laws:step(From, Action),
        #{from=>From,action=>Action,to=>To,allowed=>Allowed}
      end || From <- [absent,owned,foreign], Action <- [install,unlink]],
      io:put_chars(json:encode(Rules)), halt().`, &rows)
	table := map[[2]string]decision{}
	for _, d := range rows {
		table[[2]string{d.From, d.Action}] = d
	}
	if len(table) != 6 {
		t.Fatal("incomplete installer reference")
	}
	hegel.Test(t, func(ht *hegel.T) {
		home := ht.TempDir()
		project := filepath.Join(home, "a project")
		dir := filepath.Join(project, ".opencode", "plugins")
		if err := os.MkdirAll(dir, 0700); err != nil {
			ht.Fatal(err)
		}
		link := filepath.Join(dir, "inkmosphere.js")
		settings := filepath.Join(project, "opencode.jsonc")
		original := []byte("// unrelated project settings\n{}\n")
		if err := os.WriteFile(settings, original, 0600); err != nil {
			ht.Fatal(err)
		}
		state := "absent"
		const id = "test-build"
		own := projectPlugin(id)
		alien := bytes.Clone(own)
		alien[hegel.Draw(ht, hegel.Integers(0, len(alien)-1))] ^= byte(hegel.Draw(ht, hegel.Integers(1, 255)))
		n := hegel.Draw(ht, hegel.Integers(1, 16))
		for range n {
			action := []string{"install", "unlink", "edit", "restore", "install"}[hegel.Draw(ht, hegel.Integers(0, 4))]
			if action == "edit" || action == "restore" {
				data := alien
				state = "foreign"
				if action == "restore" {
					data = own
					state = "owned"
				}
				if err := os.WriteFile(link, data, 0600); err != nil {
					ht.Fatal(err)
				}
			} else {
				d := table[[2]string{state, action}]
				path, err := checkProject(project, home, id, action == "unlink")
				if err == nil {
					if action == "install" {
						err = linkProject(path, id)
					} else {
						err = unlinkProject(path, id)
					}
				}
				if (err == nil) != d.Allowed {
					ht.Fatalf("wrong result for %v: %v", d, err)
				}
				if !d.Allowed {
					ht.Event("foreign file preserved")
				}
				state = d.To
			}
			data, err := os.ReadFile(link)
			if state == "absent" {
				if !os.IsNotExist(err) {
					ht.Fatal("unexpected file after unlink")
				}
			} else if err != nil || !bytes.Equal(data, map[string][]byte{"owned": own, "foreign": alien}[state]) {
				ht.Fatal("plugin bytes changed without ownership")
			}
			if b, err := os.ReadFile(settings); err != nil || !bytes.Equal(b, original) {
				ht.Fatal("project settings changed")
			}
		}
	}, hegel.WithTestCases(500))
}
