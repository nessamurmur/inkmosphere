package main

import (
	"bytes"
	"crypto/sha256"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"testing"
)

const oldLauncher = "never execute the previous launcher"
const oldExe = "app/bin/paper"

func earlierHome(t *testing.T) (home, project, link, prior, root string) {
	t.Helper()
	home = t.TempDir()
	project = filepath.Join(home, "project #1")
	link = filepath.Join(project, ".opencode", "plugins", "inkmosphere.js")
	hash := sha256.Sum256([]byte(oldLauncher))
	prior = fmt.Sprintf("0.2.0-alpha.3-%s-%s-%x", runtime.GOOS, runtime.GOARCH, hash[:8])
	root = filepath.Join(home, ".inkmosphere", "versions", prior)
	putSetupFile(t, filepath.Join(root, oldExe), oldLauncher)
	putSetupFile(t, filepath.Join(root, "version.json"), "{\"version\":\"0.2.0-alpha.3\",\"build\":5}")
	putSetupFile(t, link, string(projectPlugin(prior)))
	return
}

func TestUpgradeKeepsOldAppAndOtherProjects(t *testing.T) {
	home, project, link, prior, root := earlierHome(t)
	other := filepath.Join(home, "project #2", ".opencode", "plugins", "inkmosphere.js")
	config := filepath.Join(project, "opencode.jsonc")
	paper := filepath.Join(home, "art.paper")
	putSetupFile(t, other, string(projectPlugin(prior)))
	putSetupFile(t, config, "// preserve my settings\n{}")
	putSetupFile(t, paper, "private drawing")
	for i := range 2 {
		plan, err := planProject(project, home, "new", oldExe)
		if err != nil || plan.path != link || (plan.prior == prior) != (i == 0) {
			t.Fatalf("plan %+v, %v", plan, err)
		}
		if err := plan.apply("new"); err != nil {
			t.Fatal(err)
		}
		if err := unlinkProject(link, prior); err == nil {
			t.Fatal("old launcher removed new link")
		}
	}
	for name, want := range map[string]string{link: string(projectPlugin("new")), other: string(projectPlugin(prior)),
		filepath.Join(root, oldExe): oldLauncher, config: "// preserve my settings\n{}", paper: "private drawing"} {
		if data, err := os.ReadFile(name); err != nil || string(data) != want {
			t.Fatal("changed", name, err)
		}
	}
	entries, err := os.ReadDir(filepath.Dir(link))
	if err != nil || len(entries) != 1 {
		t.Fatal("left a staging file")
	}
}

func TestUpgradeRecoveryAtHandoff(t *testing.T) {
	for _, at := range []string{"lost next", "racing edit", "racing replacement", "restart"} {
		t.Run(at, func(t *testing.T) {
			home, project, link, prior, _ := earlierHome(t)
			p, err := planProject(project, home, "new", oldExe)
			if err != nil {
				t.Fatal(err)
			}
			backup, next := filepath.Join(home, "previous"), filepath.Join(home, "next")
			before := projectPlugin(prior)
			if at == "racing edit" {
				before = []byte("a late change")
				putSetupFile(t, link, string(before))
			}
			if err = os.Rename(link, backup); err != nil {
				t.Fatal(err)
			}
			if at == "restart" {
				// The last process stopped after moving the old file. A
				// fresh plan sees no plugin and must install only one.
				for range 2 {
					plan, e := planProject(project, home, "new", oldExe)
					if e != nil {
						t.Fatal(e)
					}
					if e = plan.apply("new"); e != nil {
						t.Fatal(e)
					}
				}
				if ok, e := sameLink(link, "new"); !ok || e != nil {
					t.Fatal("retry failed", e)
				}
				return
			}
			if at != "lost next" {
				putSetupFile(t, next, string(projectPlugin("new")))
			}
			if at == "racing replacement" {
				putSetupFile(t, link, "keep the other writer")
			}
			if p.finish(backup, next) == nil {
				t.Fatal("expected failed switch")
			}
			if at == "racing replacement" {
				if ok, e := sameLink(backup, prior); !ok || e != nil {
					t.Fatal("prior file lost")
				}
				before = []byte("keep the other writer")
			}
			if data, e := os.ReadFile(link); e != nil || !bytes.Equal(data, before) {
				t.Fatal("original lost or replaced")
			}
		})
	}
}

func TestUpgradeRejectsUnverifiedInstallations(t *testing.T) {
	for _, kind := range []string{"edit", "hash", "missing", "version", "newer", "symlink", "duplicate", "raced"} {
		t.Run(kind, func(t *testing.T) {
			home, project, link, _, root := earlierHome(t)
			plan, err := planProject(project, home, "new", oldExe)
			if err != nil {
				t.Fatal(err)
			}
			switch kind {
			case "edit", "raced":
				putSetupFile(t, link, "// my plugin")
			case "hash":
				putSetupFile(t, filepath.Join(root, oldExe), "different")
			case "missing":
				if err = os.Remove(filepath.Join(root, oldExe)); err != nil {
					t.Fatal(err)
				}
			case "version":
				putSetupFile(t, filepath.Join(root, "version.json"), "{\"version\":\"other\",\"build\":4}")
			case "newer":
				putSetupFile(t, filepath.Join(root, "version.json"), "{\"version\":\"0.2.0-alpha.3\",\"build\":999999}")
			case "duplicate":
				putSetupFile(t, filepath.Join(project, ".opencode", "plugins", "inkmosphere.ts"), "// other")
			case "symlink":
				if runtime.GOOS == "windows" {
					t.Skip("symlinks can need privileges")
				}
				realPath := filepath.Join(root, "elsewhere")
				if err = os.Rename(filepath.Join(root, "app"), realPath); err != nil {
					t.Fatal(err)
				}
				if err = os.Symlink(realPath, filepath.Join(root, "app")); err != nil {
					t.Fatal(err)
				}
			}
			saved, err := os.ReadFile(link)
			if err != nil {
				t.Fatal(err)
			}
			if kind == "raced" {
				err = plan.apply("new")
			} else {
				_, err = planProject(project, home, "new", oldExe)
			}
			if err == nil {
				t.Fatal("expected refusal")
			}
			if b, err := os.ReadFile(link); err != nil || !bytes.Equal(b, saved) {
				t.Fatal("plugin changed on failure")
			}
		})
	}
}
