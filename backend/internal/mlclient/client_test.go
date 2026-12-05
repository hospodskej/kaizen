package mlclient

import (
	"context"
	"net/http"
	"net/http/httptest"
	"testing"
)

// httptest.NewServer starts a real HTTP server on a random local port, so the client is
// tested against actual HTTP without needing the Python service running.
func TestHealthOK(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/health" {
			t.Errorf("unexpected path %s", r.URL.Path)
		}
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"status":"ok","service":"ml","version":"test"}`))
	}))
	defer srv.Close()

	if err := New(srv.URL).Health(context.Background()); err != nil {
		t.Fatalf("Health() = %v, want nil", err)
	}
}

func TestHealthServerError(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusInternalServerError)
	}))
	defer srv.Close()

	if err := New(srv.URL).Health(context.Background()); err == nil {
		t.Fatal("expected an error for HTTP 500")
	}
}

func TestHealthUnreachable(t *testing.T) {
	// Port 1 on localhost is reserved and closed: the connection is refused immediately.
	if err := New("http://127.0.0.1:1").Health(context.Background()); err == nil {
		t.Fatal("expected an error when nothing is listening")
	}
}
