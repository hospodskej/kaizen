// Package atomicfile saves files so they're never left half-written, and private.
//
// Both the planner and the Google connection save personal data this way, so it lives in
// one small package instead of being copied.
package atomicfile

import (
	"fmt"
	"os"
	"path/filepath"
)

// Write replaces the file at path with data *atomically*: it writes a temporary file in
// the same folder first, then renames it over the real one. A rename is all-or-nothing, so
// a crash or full disk mid-write leaves the previous file intact instead of a broken one.
// The file is readable and writable by its owner only (mode 0600).
func Write(path string, data []byte) error {
	dir := filepath.Dir(path)
	tmp, err := os.CreateTemp(dir, "."+filepath.Base(path)+"-*") // created with mode 0600
	if err != nil {
		return fmt.Errorf("saving %s: %w", filepath.Base(path), err)
	}
	// If anything below fails, don't leave the temporary file behind. (After a successful
	// rename it no longer exists, and Remove just returns an error we ignore.)
	defer os.Remove(tmp.Name())

	if _, err := tmp.Write(data); err != nil {
		tmp.Close()
		return fmt.Errorf("saving %s: %w", filepath.Base(path), err)
	}
	// Sync asks the operating system to put the bytes on the disk itself, not just in a
	// memory cache, before we rename.
	if err := tmp.Sync(); err != nil {
		tmp.Close()
		return fmt.Errorf("saving %s: %w", filepath.Base(path), err)
	}
	if err := tmp.Close(); err != nil {
		return fmt.Errorf("saving %s: %w", filepath.Base(path), err)
	}
	if err := os.Rename(tmp.Name(), path); err != nil {
		return fmt.Errorf("saving %s: %w", filepath.Base(path), err)
	}
	return nil
}
