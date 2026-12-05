package httpapi

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"testing"
)

// fakeML satisfies MLHealthChecker without any network: it just returns err.
type fakeML struct{ err error }

func (f fakeML) Health(context.Context) error { return f.err }

// get runs one request through the handler in memory and decodes the JSON reply.
func get(t *testing.T, h http.Handler, path string) (int, map[string]any) {
	t.Helper() // failures are reported at the caller's line, not here
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, path, nil))
	var body map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatalf("response is not JSON: %v (%s)", err, rec.Body.String())
	}
	return rec.Code, body
}

// A *table-driven test*: one loop, many cases. Idiomatic Go.
func TestHealth(t *testing.T) {
	cases := []struct {
		name       string
		mlErr      error
		wantStatus string
		wantML     string
	}{
		{"all dependencies up", nil, "ok", "ok"},
		{"ml down", errors.New("connection refused"), "degraded", "unreachable"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			h := NewHandler(Deps{Version: "test", ML: fakeML{err: tc.mlErr}})
			code, body := get(t, h, "/api/v1/health")
			if code != http.StatusOK {
				t.Fatalf("HTTP %d, want 200", code)
			}
			if body["status"] != tc.wantStatus {
				t.Errorf("status = %v, want %s", body["status"], tc.wantStatus)
			}
			deps, _ := body["dependencies"].(map[string]any) // type assertion
			if deps["ml"] != tc.wantML {
				t.Errorf("dependencies.ml = %v, want %s", deps["ml"], tc.wantML)
			}
		})
	}
}

func TestUnknownAPIPathIsJSON404(t *testing.T) {
	h := NewHandler(Deps{Version: "test", ML: fakeML{}})
	code, body := get(t, h, "/api/v1/nope")
	if code != http.StatusNotFound || body["error"] != "not found" {
		t.Fatalf("got %d %v, want 404 not found", code, body)
	}
}

func TestSecurityHeaders(t *testing.T) {
	h := NewHandler(Deps{Version: "test", ML: fakeML{}})
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/api/v1/health", nil))
	if rec.Header().Get("X-Content-Type-Options") != "nosniff" {
		t.Error("missing X-Content-Type-Options")
	}
}
