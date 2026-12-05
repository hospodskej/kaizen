package httpapi

import (
	"context"
	"encoding/json"
	"net/http"
	"time"
)

// health mirrors the Health schema in api/http/backend.yaml.
type health struct {
	Status       string            `json:"status"`
	Service      string            `json:"service"`
	Version      string            `json:"version"`
	Dependencies map[string]string `json:"dependencies"`
}

// healthHandler returns a handler *function*. Returning a function that "closes over" d
// (a closure) is a common Go way to give handlers access to their dependencies.
func healthHandler(d Deps) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		// Don't let a slow dependency make the health check itself slow.
		ctx, cancel := context.WithTimeout(r.Context(), 2*time.Second)
		defer cancel()

		resp := health{
			Status:       "ok",
			Service:      "backend",
			Version:      d.Version,
			Dependencies: map[string]string{"ml": "ok"},
		}
		if err := d.ML.Health(ctx); err != nil {
			resp.Status = "degraded"
			resp.Dependencies["ml"] = "unreachable"
		}
		// 200 even when degraded: the backend itself is up and answering.
		writeJSON(w, http.StatusOK, resp)
	}
}

// writeJSON sends v as a JSON response. `any` means "a value of any type".
func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v) // _ deliberately ignores the (unhelpful here) error
}
