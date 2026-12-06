package httpapi

import (
	"context"
	"errors"
	"log/slog"
	"net/http"

	"github.com/hospodskej/kaizen/backend/internal/google"
	"github.com/hospodskej/kaizen/backend/internal/planner"
)

// EventBook is what the calendar routes need. calsync.Service provides it with Google
// sync on top; localEvents (below) provides it from the planner alone.
type EventBook interface {
	Events() []planner.Event
	AddEvent(ctx context.Context, in planner.NewEvent) (planner.Event, error)
	DeleteEvent(ctx context.Context, id string) error
}

// localEvents adapts a planner.Store to EventBook, for running without Google sync.
// *Embedding* (a field with only a type, no name) gives localEvents all of Store's
// methods; the two below are added on top, with the context EventBook asks for.
type localEvents struct{ *planner.Store }

func (l localEvents) AddEvent(_ context.Context, in planner.NewEvent) (planner.Event, error) {
	return l.Store.AddEvent(in)
}

func (l localEvents) DeleteEvent(_ context.Context, id string) error {
	return l.Store.DeleteEvent(id)
}

// registerPlanner adds the planner's routes (see /tasks and /events in
// api/http/backend.yaml). "{id}" in a pattern is a *wildcard*: it matches one path segment,
// and the handler reads it with r.PathValue("id").
func registerPlanner(mux *http.ServeMux, store *planner.Store, events EventBook) {
	mux.HandleFunc("GET /api/v1/tasks", func(w http.ResponseWriter, _ *http.Request) {
		writeJSON(w, http.StatusOK, map[string]any{"tasks": store.Tasks()})
	})

	mux.HandleFunc("POST /api/v1/tasks", func(w http.ResponseWriter, r *http.Request) {
		var in planner.NewTask
		if !decodeJSON(w, r, &in) {
			return
		}
		task, err := store.AddTask(in)
		if err != nil {
			writePlannerError(w, err)
			return
		}
		writeJSON(w, http.StatusCreated, task) // 201 Created: a new resource exists
	})

	mux.HandleFunc("PATCH /api/v1/tasks/{id}", func(w http.ResponseWriter, r *http.Request) {
		id, ok := itemID(w, r)
		if !ok {
			return
		}
		var up planner.TaskUpdate
		if !decodeJSON(w, r, &up) {
			return
		}
		task, err := store.UpdateTask(id, up)
		if err != nil {
			writePlannerError(w, err)
			return
		}
		writeJSON(w, http.StatusOK, task)
	})

	mux.HandleFunc("DELETE /api/v1/tasks/{id}", func(w http.ResponseWriter, r *http.Request) {
		if id, ok := itemID(w, r); ok {
			deleted(w, store.DeleteTask(id))
		}
	})

	mux.HandleFunc("GET /api/v1/events", func(w http.ResponseWriter, _ *http.Request) {
		writeJSON(w, http.StatusOK, map[string]any{"events": events.Events()})
	})

	mux.HandleFunc("POST /api/v1/events", func(w http.ResponseWriter, r *http.Request) {
		var in planner.NewEvent
		if !decodeJSON(w, r, &in) {
			return
		}
		event, err := events.AddEvent(r.Context(), in)
		if err != nil {
			writePlannerError(w, err)
			return
		}
		writeJSON(w, http.StatusCreated, event)
	})

	mux.HandleFunc("DELETE /api/v1/events/{id}", func(w http.ResponseWriter, r *http.Request) {
		if id, ok := itemID(w, r); ok {
			deleted(w, events.DeleteEvent(r.Context(), id))
		}
	})
}

// itemID reads and checks the {id} in the URL: exactly 16 lowercase hex characters, the
// only form the store ever creates. Anything else can't exist, so it's a 404 straight
// away, before touching the store.
func itemID(w http.ResponseWriter, r *http.Request) (string, bool) {
	id := r.PathValue("id")
	valid := len(id) == 16
	for _, c := range id { // ranging over a string gives its characters (runes)
		if !('0' <= c && c <= '9' || 'a' <= c && c <= 'f') {
			valid = false
		}
	}
	if !valid {
		writeError(w, http.StatusNotFound, "not found")
	}
	return id, valid
}

// deleted answers a DELETE: 204 No Content (success, nothing to send back) or the error.
func deleted(w http.ResponseWriter, err error) {
	if err != nil {
		writePlannerError(w, err)
		return
	}
	w.WriteHeader(http.StatusNoContent)
}

// writePlannerError turns the planner's errors into the contract's status codes. Messages
// for bad input go back to the client; anything unexpected (like a full disk) is logged
// in full on the server, and the client only hears that saving failed: internal details
// such as file paths stay private.
func writePlannerError(w http.ResponseWriter, err error) {
	switch {
	case errors.Is(err, planner.ErrInvalid):
		writeError(w, http.StatusBadRequest, err.Error())
	case errors.Is(err, planner.ErrNotFound):
		writeError(w, http.StatusNotFound, "not found")
	case errors.Is(err, planner.ErrLimit):
		writeError(w, http.StatusConflict, err.Error())
	case errors.Is(err, google.ErrUnavailable):
		// 502 Bad Gateway: a service behind us (Google) failed, not this request.
		writeError(w, http.StatusBadGateway, "Google Calendar couldn't be reached, so nothing was changed: try again")
	default:
		slog.Error("planner", "error", err)
		writeError(w, http.StatusInternalServerError, "could not save the planner")
	}
}
