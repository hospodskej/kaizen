package httpapi

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"sync"
	"testing"

	"github.com/hospodskej/kaizen/backend/internal/calsync"
	"github.com/hospodskej/kaizen/backend/internal/google"
	"github.com/hospodskej/kaizen/backend/internal/planner"
)

// googleFake is a tiny stand-in for Google's token and Calendar endpoints.
type googleFake struct {
	mu       sync.Mutex
	inserted int
	events   []map[string]any
}

func (f *googleFake) server(t *testing.T) *httptest.Server {
	mux := http.NewServeMux()
	reply := func(w http.ResponseWriter, v any) {
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(v)
	}
	mux.HandleFunc("POST /token", func(w http.ResponseWriter, _ *http.Request) {
		reply(w, map[string]any{"access_token": "access", "refresh_token": "refresh", "expires_in": 3600, "scope": google.Scope})
	})
	mux.HandleFunc("POST /revoke", func(http.ResponseWriter, *http.Request) {})
	mux.HandleFunc("GET /api/calendars/primary", func(w http.ResponseWriter, _ *http.Request) {
		reply(w, map[string]string{"timeZone": "Europe/Prague"})
	})
	mux.HandleFunc("GET /api/calendars/primary/events", func(w http.ResponseWriter, _ *http.Request) {
		f.mu.Lock()
		defer f.mu.Unlock()
		reply(w, map[string]any{"items": f.events})
	})
	mux.HandleFunc("POST /api/calendars/primary/events", func(w http.ResponseWriter, _ *http.Request) {
		f.mu.Lock()
		f.inserted++
		f.mu.Unlock()
		reply(w, map[string]string{"id": "from-google"})
	})
	s := httptest.NewServer(mux)
	t.Cleanup(s.Close)
	return s
}

// googleHandler builds the full router with the planner, the sync service and a Google
// connection pointed at the fake.
func googleHandler(t *testing.T, configured bool) (http.Handler, *googleFake, *calsync.Service) {
	t.Helper()
	fake := &googleFake{}
	srv := fake.server(t)
	dir := t.TempDir()
	store, err := planner.Open(dir)
	if err != nil {
		t.Fatal(err)
	}
	cfg := google.Config{
		RedirectURL: "http://127.0.0.1:8080/api/v1/google/callback",
		AuthURL:     srv.URL + "/auth", TokenURL: srv.URL + "/token", RevokeURL: srv.URL + "/revoke",
		APIURL: srv.URL + "/api", HTTP: srv.Client(),
	}
	if configured {
		cfg.ClientID, cfg.ClientSecret = "client", "secret"
	}
	conn, err := google.NewConnection(cfg, dir)
	if err != nil {
		t.Fatal(err)
	}
	cal := calsync.New(store, conn)
	return NewHandler(Deps{Version: "test", ML: fakeML{}, Planner: store, Calendar: cal, Google: conn}), fake, cal
}

// signIn goes through connect → (Google) → callback like a browser would, returning
// where the callback redirected to.
func signIn(t *testing.T, h http.Handler, tamper bool) string {
	t.Helper()
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, httptest.NewRequest("GET", "/api/v1/google/connect", nil))
	if rec.Code != http.StatusFound {
		t.Fatalf("connect: HTTP %d", rec.Code)
	}
	authURL, _ := url.Parse(rec.Header().Get("Location"))
	state := authURL.Query().Get("state")
	cookies := rec.Result().Cookies()
	if len(cookies) != 1 || !cookies[0].HttpOnly || cookies[0].Value != state {
		t.Fatalf("connect must set an HttpOnly cookie holding the state, got %+v", cookies)
	}

	req := httptest.NewRequest("GET", "/api/v1/google/callback?code=c&state="+url.QueryEscape(state), nil)
	if !tamper {
		req.AddCookie(cookies[0]) // the same browser comes back
	}
	rec = httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	return rec.Header().Get("Location")
}

func TestGoogleSignInThroughTheRouter(t *testing.T) {
	h, _, cal := googleHandler(t, true)
	if where := signIn(t, h, true); where != "/?google=failed" {
		t.Errorf("a callback without this browser's cookie went to %q, want /?google=failed", where)
	}
	if cal.Status().Connected {
		t.Fatal("connected through a callback from another browser")
	}
	if where := signIn(t, h, false); where != "/?google=connected" {
		t.Fatalf("callback went to %q", where)
	}
	if !cal.Status().Connected {
		t.Error("not connected after a good sign-in")
	}
}

func TestGoogleNotSetUp(t *testing.T) {
	h, _, _ := googleHandler(t, false)
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, httptest.NewRequest("GET", "/api/v1/google/connect", nil))
	if loc := rec.Header().Get("Location"); loc != "/?google=not-set-up" {
		t.Errorf("redirected to %q", loc)
	}
	code, status := call(t, h, "GET", "/api/v1/google", "")
	if code != 200 || status["configured"] != false || status["connected"] != false {
		t.Errorf("status: HTTP %d %v", code, status)
	}
	if code, _ := call(t, h, "POST", "/api/v1/google/sync", "{}"); code != http.StatusConflict {
		t.Errorf("sync while not connected: HTTP %d, want 409", code)
	}
}

func TestDeniedConsent(t *testing.T) {
	h, _, _ := googleHandler(t, true)
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, httptest.NewRequest("GET", "/api/v1/google/callback?error=access_denied", nil))
	if loc := rec.Header().Get("Location"); loc != "/?google=denied" {
		t.Errorf("redirected to %q", loc)
	}
}

func TestEventsSyncThroughTheRouter(t *testing.T) {
	h, fake, cal := googleHandler(t, true)
	signIn(t, h, false)

	code, event := call(t, h, "POST", "/api/v1/events", `{"title": "Gym", "date": "2026-12-08", "time": "18:30"}`)
	if code != http.StatusCreated || event["googleId"] != "from-google" || fake.inserted != 1 {
		t.Fatalf("create: HTTP %d %v (inserted %d)", code, event, fake.inserted)
	}

	fake.mu.Lock()
	fake.events = []map[string]any{
		{"id": "from-google", "summary": "Gym", "start": map[string]string{"dateTime": "2026-12-08T18:30:00+01:00"}},
		{"id": "theirs", "summary": "Made in Google", "start": map[string]string{"date": "2026-12-24"}},
	}
	fake.mu.Unlock()
	code, status := call(t, h, "POST", "/api/v1/google/sync", "{}")
	if code != 200 || status["lastSync"] == nil {
		t.Fatalf("sync: HTTP %d %v", code, status)
	}
	if n := len(cal.Events()); n != 2 {
		t.Errorf("%d events after the sync, want 2", n)
	}

	if code, _ := call(t, h, "DELETE", "/api/v1/google", ""); code != http.StatusNoContent {
		t.Fatalf("disconnect: HTTP %d", code)
	}
	_, list := call(t, h, "GET", "/api/v1/events", "")
	events, _ := list["events"].([]any)
	if len(events) != 1 || !strings.Contains(asJSON(events[0]), `"Gym"`) {
		t.Errorf("after disconnecting, only Kaizen's own event should remain: %v", list)
	}
}

func asJSON(v any) string {
	raw, _ := json.Marshal(v)
	return string(raw)
}
