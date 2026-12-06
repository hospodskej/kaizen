// Package httpapi turns HTTP requests into calls on the backend's internals.
//
// Handlers here should stay thin: read the request, call one piece of logic, write the
// response. Real behaviour (later: tasks, nutrition, devices...) lives in its own packages.
package httpapi

import (
	"context"
	"net/http"

	"github.com/hospodskej/kaizen/backend/internal/commands"
)

// MLHealthChecker is an *interface*: any type with a matching Health method satisfies it
// automatically (Go has no "implements" keyword). The real implementation is
// mlclient.Client; tests pass a fake. This is how Go code stays testable.
type MLHealthChecker interface {
	Health(ctx context.Context) error
}

// Deps bundles everything the HTTP layer needs. Adding a dependency later means adding a
// field here, not changing every function signature.
type Deps struct {
	Version string
	ML      MLHealthChecker
	// WebDir, when set, is a folder with the built web app served at "/".
	WebDir string
}

// NewHandler builds the router: which URL path goes to which handler function.
func NewHandler(d Deps) http.Handler {
	mux := http.NewServeMux()

	// The command line's commands. d.ML satisfies commands.MLHealthChecker too: both
	// interfaces ask for the same Health method, and that's all Go checks.
	runner := commands.NewRunner(d.Version, d.ML)

	// Since Go 1.22 patterns can include the HTTP method: "GET /path".
	mux.HandleFunc("GET /api/v1/health", healthHandler(d))
	mux.HandleFunc("POST /api/v1/commands", commandsHandler(runner))

	// Unknown /api/ paths get a JSON 404 instead of falling through to the web app.
	mux.HandleFunc("/api/", func(w http.ResponseWriter, _ *http.Request) {
		writeError(w, http.StatusNotFound, "not found")
	})

	if d.WebDir != "" {
		// In production the backend also serves the built Svelte app, so the browser sees
		// one origin (no CORS) and only one port needs exposing.
		mux.Handle("/", http.FileServer(http.Dir(d.WebDir)))
	}
	return withSecurityHeaders(mux)
}

// withSecurityHeaders is *middleware*: a handler that wraps another handler to add
// behaviour to every response (here: conservative browser security headers).
func withSecurityHeaders(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		h := w.Header()
		h.Set("X-Content-Type-Options", "nosniff")
		h.Set("X-Frame-Options", "DENY")
		h.Set("Referrer-Policy", "same-origin")
		next.ServeHTTP(w, r)
	})
}
