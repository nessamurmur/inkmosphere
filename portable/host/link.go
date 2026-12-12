package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"net/url"
	"os"
	"path"
	"path/filepath"
	"strings"
)

// A project link never contains a private path, credentials or a chat ID.
// On a machine without this installation it registers no commands or tools.
func projectPlugin(id string) []byte {
	return []byte(fmt.Sprintf(`// Managed by Inkmosphere. To remove, run the same launcher's unlink --project PATH.
import { homedir } from "node:os"
import { existsSync } from "node:fs"
import { join } from "node:path"
import { pathToFileURL } from "node:url"

export default {
  id: "inkmosphere",
  async setup(ctx) {
    const entry = join(homedir(), ".inkmosphere", "versions", %q, "opencode", "index.js")
    if (!existsSync(entry)) return
    const plugin = await import(pathToFileURL(entry).href)
    return plugin.default.setup(ctx)
  },
}
`, id))
}

func plainFile(path string) ([]byte, error) {
	st, err := os.Lstat(path)
	if err != nil {
		return nil, err
	}
	if !st.Mode().IsRegular() || st.Size() > 2<<20 {
		return nil, fmt.Errorf("check %s manually before connecting", path)
	}
	return os.ReadFile(path)
}

// Check names, not every ancestor of a different local plugin. Leave
// ambiguous JSONC syntax alone and flag a possible collision for review.
func configuredPlugin(data []byte) bool {
	var config struct {
		MCP     map[string]json.RawMessage
		Plugins []json.RawMessage
	}
	if json.Unmarshal(data, &config) != nil {
		return bytes.Contains(bytes.ToLower(data), []byte("inkmosphere"))
	}
	for name := range config.MCP {
		if strings.EqualFold(name, "inkmosphere") {
			return true
		}
	}
	for _, raw := range config.Plugins {
		var ref string
		if json.Unmarshal(raw, &ref) != nil {
			var entry struct{ Package string }
			if json.Unmarshal(raw, &entry) != nil {
				if bytes.Contains(bytes.ToLower(raw), []byte("inkmosphere")) {
					return true
				}
				continue
			}
			ref = entry.Package
		}
		if decoded, err := url.PathUnescape(ref); err == nil {
			ref = decoded
		}
		ref = strings.ToLower(strings.ReplaceAll(ref, `\`, "/"))
		base := path.Base(ref)
		if strings.Contains(base, "inkmosphere") || (base == "opencode" && strings.Contains(ref, "inkmosphere")) {
			return true
		}
	}
	return false
}

func checkProject(project, home, id string, remove bool) (string, error) {
	root, err := filepath.Abs(project)
	if err != nil {
		return "", err
	}
	root, err = filepath.EvalSymlinks(root)
	if err != nil {
		return "", err
	}
	st, err := os.Stat(root)
	if err != nil {
		return "", err
	}
	homeInfo, err := os.Stat(home)
	if err != nil {
		return "", err
	}
	if !st.IsDir() || filepath.Dir(root) == root || os.SameFile(st, homeInfo) {
		return "", errors.New("choose an existing project directory, not the home or filesystem root")
	}
	if err = checkDirs(root, ".opencode", "plugins"); err != nil {
		return "", err
	}
	dir := filepath.Join(root, ".opencode", "plugins")
	link := filepath.Join(dir, "inkmosphere.js")
	if remove {
		return link, nil
	}
	// Do not merge, reformat or print any user settings. Treat an
	// existing definition, even one in JSONC or disabled, conservatively.
	for _, folder := range []string{root, filepath.Join(root, ".opencode")} {
		for _, name := range []string{"opencode.json", "opencode.jsonc"} {
			path := filepath.Join(folder, name)
			data, err := plainFile(path)
			if os.IsNotExist(err) {
				continue
			}
			if err != nil {
				return "", err
			}
			if configuredPlugin(data) {
				return "", fmt.Errorf("check the existing Inkmosphere reference in %s first. Keep only one plugin and no separate Inkmosphere server", path)
			}
		}
	}
	for _, other := range []string{"inkmosphere", "inkmosphere.ts"} {
		path := filepath.Join(dir, other)
		if _, err := os.Lstat(path); err == nil {
			return "", fmt.Errorf("check the existing plugin at %s first", path)
		} else if !os.IsNotExist(err) {
			return "", err
		}
	}
	_, err = sameLink(link, id)
	return link, err
}
func sameLink(link, id string) (bool, error) {
	current, err := plainFile(link)
	if os.IsNotExist(err) {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	if !bytes.Equal(current, projectPlugin(id)) {
		return false, fmt.Errorf("leaving %s untouched. For an upgrade, run unlink --project PATH from the previous launcher first", link)
	}
	return true, nil
}

func linkProject(link, id string) error {
	dir := filepath.Dir(link)
	if err := os.MkdirAll(dir, 0700); err != nil {
		return err
	}
	if ok, err := sameLink(link, id); err != nil || ok {
		return err
	}
	// Publish the complete module without replacing another writer's file.
	tmp, err := os.CreateTemp(dir, ".inkmosphere-")
	if err != nil {
		return err
	}
	defer os.Remove(tmp.Name())
	_, err = tmp.Write(projectPlugin(id))
	if err = errors.Join(err, tmp.Close()); err != nil {
		return err
	}
	return os.Link(tmp.Name(), link)
}

func unlinkProject(link, id string) error {
	if ok, err := sameLink(link, id); err != nil || !ok {
		return err
	}
	return os.Remove(link)
}
