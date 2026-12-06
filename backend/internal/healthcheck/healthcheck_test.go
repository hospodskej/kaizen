package healthcheck

import (
	"context"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

func TestURLFor(t *testing.T) {
	// A table-driven test: one row per case, one loop to run them all.
	tests := []struct {
		addr    string
		want    string
		wantErr bool
	}{
		{addr: "0.0.0.0:8080", want: "http://127.0.0.1:8080/api/v1/health"},
		{addr: ":9000", want: "http://127.0.0.1:9000/api/v1/health"},
		{addr: "[::]:8080", want: "http://127.0.0.1:8080/api/v1/health"},
		{addr: "127.0.0.1:8080", want: "http://127.0.0.1:8080/api/v1/health"},
		{addr: "[::1]:8080", want: "http://[::1]:8080/api/v1/health"},
		{addr: "8080", wantErr: true},
	}
	for _, tt := range tests {
		got, err := URLFor(tt.addr)
		if tt.wantErr {
			if err == nil {
				t.Errorf("URLFor(%q): want an error, got %q", tt.addr, got)
			}
			continue
		}
		if err != nil || got != tt.want {
			t.Errorf("URLFor(%q) = %q, %v; want %q", tt.addr, got, err, tt.want)
		}
	}
}

func TestProbe(t *testing.T) {
	client := &http.Client{Timeout: time.Second}

	// httptest.NewServer starts a real HTTP server on a random local port for the test.
	ok := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusOK)
	}))
	defer ok.Close()
	if err := Probe(context.Background(), client, ok.URL); err != nil {
		t.Errorf("healthy server: unexpected error %v", err)
	}

	failing := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusServiceUnavailable)
	}))
	defer failing.Close()
	if err := Probe(context.Background(), client, failing.URL); err == nil {
		t.Error("server answering 503: want an error, got nil")
	}

	// A server that was closed: nothing listens on its port any more.
	gone := httptest.NewServer(http.NotFoundHandler())
	gone.Close()
	if err := Probe(context.Background(), client, gone.URL); err == nil {
		t.Error("unreachable server: want an error, got nil")
	}
}
