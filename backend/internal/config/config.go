// Package config reads the backend's settings from environment variables.
//
// Settings live in the environment (not in code) so the same binary runs on your laptop,
// in Docker and on a server, each with different values. This is the "12-factor app" idea.
package config

import (
	"fmt"
	"net/url"
	"os"
	"time"
)

// Config is a *struct*: a named group of fields. Capitalised names (Addr, MLURL...) are
// *exported*, i.e. visible to other packages; lowercase names are private to this package.
type Config struct {
	// Addr is the host:port the HTTP server listens on. Defaults to localhost only, so
	// nothing on the network can reach it unless you deliberately change it.
	Addr string
	// MLURL is the base URL of the internal Python ML service.
	MLURL string
	// WebDir is an optional folder with the built web app (web/dist) to serve at "/".
	// Empty means "API only" (in development, Vite serves the web app instead).
	WebDir string
	// DataDir is the folder where personal data (the planner) is saved. Relative paths
	// are relative to where the backend runs: "data" means backend/data/ in development,
	// which git ignores. In Docker it's /data, a volume.
	DataDir string
	// ShutdownTimeout is how long in-flight requests get to finish when stopping.
	ShutdownTimeout time.Duration
}

// Load builds a Config from environment variables, falling back to defaults.
//
// Go functions can return several values. Returning (value, error) is the standard way
// to report failure: the caller must check err before using the value.
func Load() (Config, error) {
	cfg := Config{ // := declares a new variable and infers its type from the value
		Addr:            getenv("KAIZEN_ADDR", "127.0.0.1:8080"),
		MLURL:           getenv("KAIZEN_ML_URL", "http://127.0.0.1:8001"),
		WebDir:          os.Getenv("KAIZEN_WEB_DIR"),
		DataDir:         getenv("KAIZEN_DATA_DIR", "data"),
		ShutdownTimeout: 10 * time.Second,
	}

	// Validate early: a bad URL should stop startup with a clear message, not fail later.
	u, err := url.Parse(cfg.MLURL)
	if err != nil || u.Scheme == "" || u.Host == "" {
		return Config{}, fmt.Errorf("KAIZEN_ML_URL must be an absolute URL, got %q", cfg.MLURL)
	}
	return cfg, nil
}

// getenv returns the variable's value, or fallback when it is unset or empty.
func getenv(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}
