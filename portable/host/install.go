package main

import (
	"context"
	"crypto/sha256"
	_ "embed"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"time"
)

// The same packaging pass specifies both the ZIP and the companion files
// which this particular executable may install. Nothing else is copied.
//
//go:embed bundle.json
var bundleJSON []byte

type companion struct {
	SHA256     string
	Executable bool
}
type bundle struct {
	Exe   string
	Files map[string]companion
}

func setup(action string, args []string) error {
	flags := flag.NewFlagSet(action, flag.ContinueOnError)
	project := flags.String("project", "", "link an existing OpenCode project directory")
	dry := flags.Bool("dry-run", false, "check files and show the plan without making changes")
	if err := flags.Parse(args); err != nil {
		return err
	}
	if flags.NArg() != 0 || (action == "unlink" && *project == "") {
		return fmt.Errorf("use inkmosphere %s --project PATH", action)
	}
	home, err := os.UserHomeDir()
	if err != nil || !filepath.IsAbs(home) {
		return errors.New("set a valid user home directory")
	}
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	exe, err = filepath.EvalSymlinks(exe)
	if err != nil {
		return err
	}
	var builds map[string]bundle
	if err = json.Unmarshal(bundleJSON, &builds); err != nil {
		return err
	}
	b := builds[runtime.GOOS]
	if b.Exe == "" || len(b.Files) == 0 {
		return errors.New("no installer for this operating system")
	}
	source := exe
	for range strings.Split(b.Exe, "/") {
		source = filepath.Dir(source)
	}
	if filepath.Join(source, b.Exe) != exe {
		return errors.New("run the launcher under its original name in the extracted package")
	}
	hash, err := digest(exe, io.Discard)
	if err != nil {
		return err
	}
	b.Files[b.Exe] = companion{hash, true}
	id := installationID(release.Version, hash)
	parent := filepath.Join(home, ".inkmosphere", "versions")
	destination := filepath.Join(parent, id)
	var plan projectPlan
	if *project != "" {
		if action == "unlink" {
			plan.path, err = checkProject(*project, home, id, true)
		} else {
			plan, err = planProject(*project, home, id, b.Exe)
		}
		if err != nil {
			return err
		}
	}
	link := plan.path
	if action == "unlink" {
		if *dry {
			fmt.Println("Would unlink", link)
			return nil
		}
		if err := unlinkProject(link, id); err != nil {
			return err
		}
		fmt.Println("Unlinked", link, "· restart OpenCode. Papers and installations are unchanged.")
		return nil
	}
	if err = b.transfer(source, ""); err != nil {
		return fmt.Errorf("extract the complete matching package: %w", err)
	}
	if err = checkDirs(home, ".inkmosphere", "versions", id); err != nil {
		return err
	}
	if *dry {
		fmt.Println("Would install", destination)
		if plan.prior != "" {
			fmt.Println("Would upgrade the managed link at", link, "from", plan.prior)
		} else if link != "" {
			fmt.Println("Would link", link)
		}
		return nil
	}
	if err = b.install(source, destination); err != nil {
		return err
	}
	installed := filepath.Join(destination, b.Exe)
	if err = checkTools(installed); err != nil {
		return err
	}
	fmt.Println("Verified the package, sample data and local MCP tools at", installed)
	if link == "" {
		fmt.Println("Open the installed launcher with --sample. To connect a project, run it with install --project PATH.")
		return nil
	}
	// Copying and checking tools takes time. Recheck the entire project
	// before committing, including intervening edits to its configuration.
	latest, err := planProject(*project, home, id, b.Exe)
	if err != nil {
		return err
	}
	if latest != plan {
		return errors.New("project changed during setup. Check the existing link and retry")
	}
	if err = plan.apply(id); err != nil {
		return err
	}
	if plan.prior != "" {
		fmt.Println("Upgraded", link, "· the previous app, settings and papers are unchanged.")
	} else {
		fmt.Println("Linked", link)
	}
	fmt.Println("Restart OpenCode in this project and reopen your intended chat. Run /paper sample. No prompt has been sent.")
	return nil
}

// Only traverse ordinary directories below the chosen root. Do not read
// through a symlink or redirect a write into another project.
func checkDirs(root string, names ...string) error {
	for _, name := range names {
		root = filepath.Join(root, name)
		st, err := os.Lstat(root)
		if os.IsNotExist(err) {
			return nil
		}
		if err != nil {
			return err
		}
		if !st.IsDir() || st.Mode()&os.ModeSymlink != 0 {
			return fmt.Errorf("expected a real directory at %s", root)
		}
	}
	return nil
}
func digest(path string, to io.Writer) (string, error) {
	st, err := os.Lstat(path)
	if err != nil {
		return "", err
	}
	if !st.Mode().IsRegular() {
		return "", fmt.Errorf("expected a regular file at %s", path)
	}
	f, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer f.Close()
	hash := sha256.New()
	if _, err = io.Copy(io.MultiWriter(to, hash), f); err != nil {
		return "", err
	}
	return hex.EncodeToString(hash.Sum(nil)), nil
}

func (b bundle) transfer(source, target string) error {
	for name, file := range b.Files {
		if !filepath.IsLocal(name) {
			return errors.New("bad package path")
		}
		if err := checkDirs(source, strings.Split(filepath.ToSlash(filepath.Dir(name)), "/")...); err != nil {
			return err
		}
		var out io.Writer = io.Discard
		var dst *os.File
		if target != "" {
			path := filepath.Join(target, name)
			if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
				return err
			}
			var mode os.FileMode = 0600
			if file.Executable {
				mode = 0700
			}
			var err error
			dst, err = os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, mode)
			if err != nil {
				return err
			}
			out = dst
		}
		hash, err := digest(filepath.Join(source, name), out)
		if dst != nil {
			err = errors.Join(err, dst.Close())
		}
		if err != nil {
			return err
		}
		if hash != file.SHA256 {
			return fmt.Errorf("different contents in %s", name)
		}
	}
	return nil
}

func (b bundle) install(source, destination string) error {
	if _, err := os.Lstat(destination); err == nil {
		if err = b.transfer(destination, ""); err != nil {
			return fmt.Errorf("leaving the existing installation untouched: %w", err)
		}
		return nil
	} else if !os.IsNotExist(err) {
		return err
	}
	parent := filepath.Dir(destination)
	if err := os.MkdirAll(parent, 0700); err != nil {
		return err
	}
	tmp, err := os.MkdirTemp(parent, ".install-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(tmp)
	if err = b.transfer(source, tmp); err != nil {
		return err
	}
	return os.Rename(tmp, destination)
}

// Exercise the installed executable through its real stdio entry point.
// No active session, user document, microphone, browser or provider is used.
func checkTools(exe string) error {
	raw, err := files.ReadFile("assets/sample.json")
	var sample []event
	if err != nil || json.Unmarshal(raw, &sample) != nil || len(sample) == 0 {
		return errors.New("missing sample data")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, exe, "mcp")
	cmd.Stdin = strings.NewReader(`{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"inkmosphere-setup","version":"1"}}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
`)
	data, err := cmd.Output()
	if err != nil {
		return fmt.Errorf("could not start the installed MCP server: %w", err)
	}
	var hello struct {
		Result struct {
			ServerInfo struct{ Name, Version string }
		}
	}
	var list struct {
		Result struct{ Tools []struct{ Name string } }
	}
	dec := json.NewDecoder(strings.NewReader(string(data)))
	if dec.Decode(&hello) != nil || hello.Result.ServerInfo.Name != "inkmosphere" || hello.Result.ServerInfo.Version != release.Version || dec.Decode(&list) != nil {
		return errors.New("unexpected MCP startup response")
	}
	names := map[string]bool{}
	for _, tool := range list.Result.Tools {
		names[tool.Name] = true
	}
	for _, name := range []string{"read_sheet", "read_ink", "propose_ink", "propose_edit", "reply_on_paper"} {
		if !names[name] {
			return fmt.Errorf("missing MCP tool %s", name)
		}
	}
	return nil
}
