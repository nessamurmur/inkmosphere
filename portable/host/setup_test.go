package main

import (
	"bytes"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"testing"
)

func putSetupFile(t *testing.T, path string, contents string) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte(contents), 0600); err != nil {
		t.Fatal(err)
	}
}

func TestSetupCopiesVerifiedFilesOnly(t *testing.T) {
	home := t.TempDir()
	packageDir := filepath.Join(home, "unpacked")
	putSetupFile(t, filepath.Join(packageDir, "local.paper"), "never install user files")
	b := bundle{Exe: "open", Files: map[string]companion{}}
	for _, name := range []string{"open", "opencode/index.js", "speech/model.tar.gz"} {
		file := filepath.Join(packageDir, name)
		putSetupFile(t, file, "clean: "+name)
		hash, err := digest(file, io.Discard)
		if err != nil {
			t.Fatal(err)
		}
		b.Files[name] = companion{hash, name == "open"}
	}
	target := filepath.Join(home, "installs", "the version")
	for range 2 {
		if err := b.install(packageDir, target); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := os.Stat(filepath.Join(target, "local.paper")); !os.IsNotExist(err) {
		t.Fatal("unlisted file copied")
	}
	if err := b.transfer(target, ""); err != nil {
		t.Fatal(err)
	}
	putSetupFile(t, filepath.Join(target, "opencode/index.js"), "changed")
	if b.install(packageDir, target) == nil {
		t.Fatal("accepted modified installation")
	}
	got, err := os.ReadFile(filepath.Join(target, "opencode/index.js"))
	if err != nil || string(got) != "changed" {
		t.Fatal("overwrote previous installation")
	}
	putSetupFile(t, filepath.Join(packageDir, "speech/model.tar.gz"), "different version")
	if b.install(packageDir, target+"next") == nil {
		t.Fatal("installed mismatched speech")
	}
	items, err := os.ReadDir(filepath.Dir(target))
	if err != nil || len(items) != 1 || items[0].Name() != "the version" {
		t.Fatal("partial install survived")
	}
}

func TestProjectInstallIsScoped(t *testing.T) {
	home := t.TempDir()
	project := filepath.Join(home, "sketch #1")
	config := filepath.Join(project, "opencode.jsonc")
	settings := "// Preserve comments and trailing commas\n{\"plugins\": [\"example\"],}\n"
	putSetupFile(t, config, settings)
	if _, err := checkProject(home, home, "one", false); err == nil {
		t.Fatal("global link")
	}
	path, err := checkProject(project, home, "one", false)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = os.Stat(filepath.Dir(path)); !os.IsNotExist(err) {
		t.Fatal("preflight wrote files")
	}
	for range 2 {
		if err := linkProject(path, "one"); err != nil {
			t.Fatal(err)
		}
	}
	if linkProject(path, "two") == nil || unlinkProject(path, "two") == nil {
		t.Fatal("changed a different version")
	}
	b, err := os.ReadFile(path)
	if err != nil || bytes.Contains(b, []byte(home)) || !bytes.Equal(b, projectPlugin("one")) {
		t.Fatal("unexpected project link")
	}
	for range 2 {
		if err := unlinkProject(path, "one"); err != nil {
			t.Fatal(err)
		}
	}
	if got, err := os.ReadFile(config); err != nil || string(got) != settings {
		t.Fatal("settings changed")
	}
	putSetupFile(t, config, `{"mcp":{"Inkmosphere":{"enabled":false}}}`)
	if _, err := checkProject(project, home, "one", false); err == nil {
		t.Fatal("ignored an existing server")
	}
	for _, data := range []string{
		`{"plugins":["/work/inkmosphere/source/proofs/terminal"]}`,
		`{"plugins":[{"package":"./charts"}],"name":"Inkmosphere trial"}`,
		`{"mcp":{"other":{"enabled":false}}}`,
	} {
		putSetupFile(t, config, data)
		if _, err := checkProject(project, home, "one", false); err != nil {
			t.Fatal("unrelated plugin blocked", err)
		}
	}
	for _, data := range []string{
		`{"plugins":["/opt/Inkmosphere/opencode"]}`,
		`{"plugins":[{"package":"@team/inkmosphere@2"}]}`,
		`{"plugins":["C:\\Apps\\Inkmosphere\\opencode\\"]}`,
		`{"plugins":["file:///usr/share/.inkmosphere/versions/v1/opencode"]}`,
	} {
		putSetupFile(t, config, data)
		if _, err := checkProject(project, home, "one", false); err == nil {
			t.Fatal("replaced another plugin")
		}
	}
	putSetupFile(t, config, "{}")
	putSetupFile(t, filepath.Join(filepath.Dir(path), "inkmosphere.ts"), "existing")
	if _, err := checkProject(project, home, "one", false); err == nil {
		t.Fatal("would install a second plugin")
	}
}

func TestSetupRejectsRedirects(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("symlink permissions vary")
	}
	home := t.TempDir()
	project := filepath.Join(home, "project")
	other := filepath.Join(home, "other")
	putSetupFile(t, filepath.Join(other, "plugins", "inkmosphere.js"), "private")
	if err := os.Mkdir(project, 0700); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(other, filepath.Join(project, ".opencode")); err != nil {
		t.Fatal(err)
	}
	for _, remove := range []bool{false, true} {
		if _, err := checkProject(project, home, "one", remove); err == nil {
			t.Fatal("followed plugin directory link")
		}
	}
	path := filepath.Join(home, "linked.js")
	if err := os.Symlink(filepath.Join(other, "plugins", "inkmosphere.js"), path); err != nil {
		t.Fatal(err)
	}
	if _, err := digest(path, io.Discard); err == nil {
		t.Fatal("copied symlink")
	}
	if unlinkProject(path, "one") == nil {
		t.Fatal("deleted symlink")
	}
}
