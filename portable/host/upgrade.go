package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"strings"
)

type projectPlan struct {
	path, prior string
}

func installationID(version, hash string) string {
	return fmt.Sprintf("%s-%s-%s-%s", version, runtime.GOOS, runtime.GOARCH, hash[:16])
}

func planProject(project, home, id, exe string) (projectPlan, error) {
	link, err := checkProject(project, home, id, false)
	if err == nil {
		return projectPlan{path: link}, nil
	}
	// checkProject returns a path only after excluding settings conflicts
	// and alternate plugins. Only a mismatched link can be an upgrade.
	if link != "" {
		if old := previousInstallation(link, home, exe); old != "" {
			return projectPlan{path: link, prior: old}, nil
		}
	}
	return projectPlan{}, err
}

func previousInstallation(link, home, exe string) string {
	plugin, err := plainFile(link)
	if err != nil || checkDirs(home, ".inkmosphere", "versions") != nil {
		return ""
	}
	parent := filepath.Join(home, ".inkmosphere", "versions")
	entries, err := os.ReadDir(parent)
	if err != nil {
		return ""
	}
	// Compare the whole file to our own template. Never parse a path out
	// of JavaScript or execute anything from an earlier version.
	for _, entry := range entries {
		id := entry.Name()
		if !entry.IsDir() || !bytes.Equal(plugin, projectPlugin(id)) {
			continue
		}
		parts := strings.Split(exe, "/")
		if checkDirs(parent, append([]string{id}, parts[:len(parts)-1]...)...) != nil {
			return ""
		}
		root := filepath.Join(parent, id)
		var old struct {
			Version string
			Build   int
		}
		meta, err := plainFile(filepath.Join(root, "version.json"))
		if err != nil || json.Unmarshal(meta, &old) != nil ||
			old.Build < 1 || old.Build >= release.Build || old.Version == "" || old.Version == release.Version {
			return ""
		}
		hash, err := digest(filepath.Join(root, exe), io.Discard)
		if err == nil && installationID(old.Version, hash) == id {
			return id
		}
		return ""
	}
	return ""
}

func (p projectPlan) apply(id string) error {
	if p.prior == "" {
		return linkProject(p.path, id)
	}
	root := filepath.Clean(filepath.Join(filepath.Dir(p.path), "..", ".."))
	if err := checkDirs(root, ".opencode", "plugins"); err != nil {
		return err
	}
	if ok, err := sameLink(p.path, p.prior); err != nil || !ok {
		return errors.New("project link changed. Check the project and retry")
	}
	dir, err := os.MkdirTemp(filepath.Dir(p.path), ".inkmosphere-")
	if err != nil {
		return err
	}
	defer os.Remove(dir)
	next, backup := filepath.Join(dir, "next"), filepath.Join(dir, "previous")
	defer os.Remove(next)
	if err := os.WriteFile(next, projectPlugin(id), 0600); err != nil {
		return err
	}
	// If the project moved to a filesystem without hard links, leave the
	// original file in place. Both publish and rollback require this.
	if err := os.Link(next, backup); err != nil {
		return err
	}
	if err := os.Remove(backup); err != nil {
		return err
	}
	// Move aside, verify again and install without replacing a concurrent
	// writer. Neither temporary file is a discoverable plugin. A retry
	// after interruption can install an absent link or reuse the new one.
	if err := os.Rename(p.path, backup); err != nil {
		return err
	}
	return p.finish(backup, next)
}

func (p projectPlan) finish(backup, next string) error {
	valid, err := sameLink(backup, p.prior)
	if err == nil && valid {
		err = os.Link(next, p.path)
		if err == nil {
			return os.Remove(backup)
		}
	}
	if restore := os.Link(backup, p.path); restore != nil {
		return fmt.Errorf("could not complete the upgrade. Preserved the previous file at %s: %w", backup, restore)
	}
	return errors.Join(errors.New("could not upgrade the link. Restored the previous file"), os.Remove(backup), err)
}
