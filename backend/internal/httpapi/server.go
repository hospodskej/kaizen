// Package httpapi turns HTTP requests into calls on the backend's internals.
//
// Handlers here should stay thin: read the request, call one piece of logic, write the
// response. Real behaviour (later: tasks, nutrition, devices...) lives in its own packages.
package httpapi

import (
	"context"
	"net/http"

	"github.com/hospodskej/kaizen/backend/internal/calsync"
	"github.com/hospodskej/kaizen/backend/internal/commands"
	"github.com/hospodskej/kaizen/backend/internal/google"
	"github.com/hospodskej/kaizen/backend/internal/planner"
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
	// Planner stores tasks and events. Tests that don't need it leave it nil, and the
	// planner's routes then don't exist.
	Planner *planner.Store
	// Calendar and Google add Google Calendar sync on top of the planner. Both or
	// neither; without them, events are simply local.
	Calendar *calsync.Service
	Google   *google.Connection
}

// NewHandler builds the router: which URL path goes to which handler function.
func NewHandler(d Deps) http.Handler {
	mux := http.NewServeMux()

	// The command line's commands. d.ML satisfies commands.MLHealthChecker too: both
	// interfaces ask for the same Health method, and that's all Go checks.
	//
	// A Go subtlety: an interface holding a nil pointer is *not* nil. Passing d.Planner
	// straight in when it's nil would give the runner a non-nil TaskBook that crashes
	// when used, so we only set it when there really is a planner.
	var tasks commands.TaskBook
	if d.Planner != nil {
		tasks = d.Planner
	}
	var sync commands.Syncer // same subtlety
	if d.Calendar != nil {
		sync = d.Calendar
	}
	runner := commands.NewRunner(d.Version, d.ML, tasks, sync)

	// Since Go 1.22 patterns can include the HTTP method: "GET /path".
	mux.HandleFunc("GET /api/v1/health", healthHandler(d))
	mux.HandleFunc("POST /api/v1/commands", commandsHandler(runner))
	if d.Planner != nil {
		var events EventBook = localEvents{d.Planner}
		if d.Calendar != nil {
			events = d.Calendar
		}
		registerPlanner(mux, d.Planner, events) // see planner.go
	}
	if d.Calendar != nil && d.Google != nil {
		registerGoogle(mux, d.Calendar, d.Google) // see google.go
	}

	// Unknown /api/ paths get a JSON 404 instead of falling through to the web app.
	mux.HandleFunc("/api/", func(w http.ResponseWriter, _ *http.Request) {
		writeError(w, http.StatusNotFound, "not found")
	})

	if d.WebDir != "" {
		// In production the backend also serves the built Svelte app, so the browser sees
		// one origin (no CORS) and only one port needs exposing.
		mux.Handle("/", http.FileServer(http.Dir(d.WebDir)))
	}
	// Middleware wraps the router like layers of an onion: a request passes through the
	// security headers, then the cross-origin check, then reaches the route. See
	// security.go.
	return withSecurityHeaders(withCrossOriginProtection(mux))
}
