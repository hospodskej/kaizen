package google

import (
	"context"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

// fakeGoogle imitates Google's token, revoke and Calendar endpoints, checking what Kaizen
// sends the way Google would, and recording what happened for the tests to inspect.
type fakeGoogle struct {
	mu        sync.Mutex
	challenge string // the PKCE challenge from the sign-in URL
	scope     string // what the fake grants
	revoked   bool   // refresh tokens stop working
	refreshes int
	revokes   int
	inserted  []map[string]any
	deleted   []string
	staleOnce bool // answer the next API call with 401, once
	events    []map[string]any
}

func (f *fakeGoogle) handler(t *testing.T) http.Handler {
	mux := http.NewServeMux()
	writeJSON := func(w http.ResponseWriter, status int, v any) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(status)
		_ = json.NewEncoder(w).Encode(v)
	}
	mux.HandleFunc("POST /token", func(w http.ResponseWriter, r *http.Request) {
		f.mu.Lock()
		defer f.mu.Unlock()
		_ = r.ParseForm()
		if r.Form.Get("client_secret") != "secret" {
			writeJSON(w, 401, map[string]string{"error": "invalid_client"})
			return
		}
		switch r.Form.Get("grant_type") {
		case "authorization_code":
			sum := sha256.Sum256([]byte(r.Form.Get("code_verifier")))
			if r.Form.Get("code") != "good-code" || base64.RawURLEncoding.EncodeToString(sum[:]) != f.challenge {
				writeJSON(w, 400, map[string]string{"error": "invalid_grant"})
				return
			}
			writeJSON(w, 200, map[string]any{"access_token": "access-1", "refresh_token": "refresh-1", "expires_in": 3600, "scope": f.scope})
		case "refresh_token":
			f.refreshes++
			if f.revoked {
				writeJSON(w, 400, map[string]string{"error": "invalid_grant"})
				return
			}
			writeJSON(w, 200, map[string]any{"access_token": fmt.Sprint("access-r", f.refreshes), "expires_in": 3600})
		}
	})
	mux.HandleFunc("POST /revoke", func(w http.ResponseWriter, _ *http.Request) {
		f.mu.Lock()
		f.revokes++
		f.mu.Unlock()
	})
	// Every API call must carry a bearer token; "stale" ones get 401 once.
	api := func(next http.HandlerFunc) http.HandlerFunc {
		return func(w http.ResponseWriter, r *http.Request) {
			f.mu.Lock()
			stale := f.staleOnce
			f.staleOnce = false
			f.mu.Unlock()
			if !strings.HasPrefix(r.Header.Get("Authorization"), "Bearer access-") || stale {
				writeJSON(w, 401, map[string]any{"error": map[string]any{"code": 401}})
				return
			}
			next(w, r)
		}
	}
	mux.HandleFunc("GET /api/calendars/primary", api(func(w http.ResponseWriter, _ *http.Request) {
		writeJSON(w, 200, map[string]string{"timeZone": "Europe/Prague"})
	}))
	mux.HandleFunc("GET /api/calendars/primary/events", api(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Query().Get("singleEvents") != "true" {
			t.Error("events must be listed with singleEvents=true")
		}
		f.mu.Lock()
		defer f.mu.Unlock()
		// Two pages: the first item, then the rest.
		if r.URL.Query().Get("pageToken") == "" {
			writeJSON(w, 200, map[string]any{"items": f.events[:1], "nextPageToken": "page-2"})
			return
		}
		writeJSON(w, 200, map[string]any{"items": f.events[1:]})
	}))
	mux.HandleFunc("POST /api/calendars/primary/events", api(func(w http.ResponseWriter, r *http.Request) {
		var body map[string]any
		_ = json.NewDecoder(r.Body).Decode(&body)
		f.mu.Lock()
		f.inserted = append(f.inserted, body)
		id := fmt.Sprint("g", len(f.inserted))
		f.mu.Unlock()
		writeJSON(w, 200, map[string]any{"id": id})
	}))
	mux.HandleFunc("DELETE /api/calendars/primary/events/{id}", api(func(w http.ResponseWriter, r *http.Request) {
		f.mu.Lock()
		f.deleted = append(f.deleted, r.PathValue("id"))
		f.mu.Unlock()
		if r.PathValue("id") == "already-gone" {
			w.WriteHeader(http.StatusGone)
			return
		}
		w.WriteHeader(http.StatusNoContent)
	}))
	return mux
}

// setup starts a fake Google and returns a Connection pointed at it, in a temp folder.
func setup(t *testing.T) (*Connection, *fakeGoogle, string) {
	t.Helper()
	fake := &fakeGoogle{scope: Scope}
	server := httptest.NewServer(fake.handler(t))
	t.Cleanup(server.Close)
	dir := t.TempDir()
	cfg := Config{
		ClientID: "client", ClientSecret: "secret", RedirectURL: "http://127.0.0.1:8080/api/v1/google/callback",
		AuthURL: server.URL + "/auth", TokenURL: server.URL + "/token", RevokeURL: server.URL + "/revoke",
		APIURL: server.URL + "/api", HTTP: server.Client(),
	}
	conn, err := NewConnection(cfg, dir)
	if err != nil {
		t.Fatal(err)
	}
	return conn, fake, dir
}

// connect runs the whole sign-in against the fake.
func connect(t *testing.T, conn *Connection, fake *fakeGoogle) {
	t.Helper()
	authURL, state, err := conn.Start()
	if err != nil {
		t.Fatal(err)
	}
	u, _ := url.Parse(authURL)
	fake.challenge = u.Query().Get("code_challenge")
	if err := conn.Finish(context.Background(), state, "good-code"); err != nil {
		t.Fatalf("Finish: %v", err)
	}
}

func TestSignIn(t *testing.T) {
	conn, fake, dir := setup(t)
	authURL, state, err := conn.Start()
	if err != nil {
		t.Fatal(err)
	}
	q, _ := url.Parse(authURL)
	for key, want := range map[string]string{
		"client_id": "client", "scope": Scope, "state": state, "response_type": "code",
		"code_challenge_method": "S256", "access_type": "offline",
	} {
		if got := q.Query().Get(key); got != want {
			t.Errorf("auth URL %s = %q, want %q", key, got, want)
		}
	}

	if err := conn.Finish(context.Background(), "someone-elses-state", "good-code"); !errors.Is(err, ErrBadFlow) {
		t.Errorf("unknown state: %v, want ErrBadFlow", err)
	}
	fake.challenge = q.Query().Get("code_challenge")
	if err := conn.Finish(context.Background(), state, "good-code"); err != nil {
		t.Fatalf("Finish: %v", err)
	}
	if !conn.Connected() {
		t.Fatal("not connected after a good sign-in")
	}
	if err := conn.Finish(context.Background(), state, "good-code"); !errors.Is(err, ErrBadFlow) {
		t.Errorf("reusing a state: %v, want ErrBadFlow", err)
	}

	info, err := os.Stat(filepath.Join(dir, tokenFile))
	if err != nil || info.Mode().Perm() != 0o600 {
		t.Fatalf("token file: %v, permissions %v (want 600)", err, info.Mode().Perm())
	}
	again, _ := NewConnection(conn.cfg, dir) // as after a restart
	if !again.Connected() {
		t.Error("the saved token wasn't loaded")
	}
}

func TestSignInTimesOut(t *testing.T) {
	conn, fake, _ := setup(t)
	authURL, state, _ := conn.Start()
	u, _ := url.Parse(authURL)
	fake.challenge = u.Query().Get("code_challenge")
	conn.now = func() time.Time { return time.Now().Add(flowLifetime + time.Minute) }
	if err := conn.Finish(context.Background(), state, "good-code"); !errors.Is(err, ErrBadFlow) {
		t.Errorf("late callback: %v, want ErrBadFlow", err)
	}
}

func TestMissingScopeIsRefused(t *testing.T) {
	conn, fake, _ := setup(t)
	fake.scope = "openid email" // calendar access unticked on the consent page
	authURL, state, _ := conn.Start()
	u, _ := url.Parse(authURL)
	fake.challenge = u.Query().Get("code_challenge")
	if err := conn.Finish(context.Background(), state, "good-code"); !errors.Is(err, ErrMissingScope) {
		t.Errorf("got %v, want ErrMissingScope", err)
	}
	if conn.Connected() || fake.revokes != 1 {
		t.Errorf("connected=%v revokes=%d: the useless grant should be revoked, not kept", conn.Connected(), fake.revokes)
	}
}

func TestNotConfigured(t *testing.T) {
	conn, err := NewConnection(Config{}, t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	if _, _, err := conn.Start(); !errors.Is(err, ErrNotConfigured) {
		t.Errorf("got %v, want ErrNotConfigured", err)
	}
}

func TestRefreshAndRevocation(t *testing.T) {
	conn, fake, dir := setup(t)
	connect(t, conn, fake)

	conn.now = func() time.Time { return time.Now().Add(2 * time.Hour) } // token expired
	if _, err := conn.TimeZone(context.Background()); err != nil {
		t.Fatalf("with an expired token: %v", err)
	}
	if fake.refreshes != 1 {
		t.Errorf("refreshes = %d, want 1", fake.refreshes)
	}

	fake.revoked = true // you removed Kaizen's access in your Google account
	conn.now = func() time.Time { return time.Now().Add(4 * time.Hour) }
	if _, err := conn.ListEvents(context.Background(), "2026-12-01", "2026-12-31"); !errors.Is(err, ErrNotConnected) {
		t.Errorf("after revocation: %v, want ErrNotConnected", err)
	}
	if conn.Connected() {
		t.Error("still connected after Google revoked access")
	}
	if _, err := os.Stat(filepath.Join(dir, tokenFile)); !os.IsNotExist(err) {
		t.Error("the useless token file was kept")
	}
}

func TestStaleTokenIsRefreshedAndRetried(t *testing.T) {
	conn, fake, _ := setup(t)
	connect(t, conn, fake)
	fake.staleOnce = true
	if _, err := conn.TimeZone(context.Background()); err != nil {
		t.Fatalf("after one 401: %v", err)
	}
	if fake.refreshes != 1 {
		t.Errorf("refreshes = %d, want 1", fake.refreshes)
	}
}

func TestListEvents(t *testing.T) {
	conn, fake, _ := setup(t)
	connect(t, conn, fake)
	fake.events = []map[string]any{
		{"id": "a", "summary": "Gym", "start": map[string]any{"dateTime": "2026-12-08T18:30:00+01:00"}},
		{"id": "b", "summary": "Christmas\nEve", "start": map[string]any{"date": "2026-12-24"}},
		{"id": "c", "status": "cancelled", "summary": "gone", "start": map[string]any{"date": "2026-12-25"}},
		{"id": "d", "start": map[string]any{"date": "2026-12-26"}},
		{"id": "e", "summary": "bad", "start": map[string]any{"dateTime": "tomorrow"}},
	}
	got, err := conn.ListEvents(context.Background(), "2026-12-01", "2026-12-31")
	if err != nil {
		t.Fatal(err)
	}
	want := []RemoteEvent{
		{ID: "a", Title: "Gym", Date: "2026-12-08", Time: "18:30"},
		{ID: "b", Title: "Christmas Eve", Date: "2026-12-24"},
		{ID: "d", Title: "(no title)", Date: "2026-12-26"},
	}
	if fmt.Sprint(got) != fmt.Sprint(want) {
		t.Errorf("got %+v\nwant %+v", got, want)
	}
}

func TestInsertAndDelete(t *testing.T) {
	conn, fake, _ := setup(t)
	connect(t, conn, fake)
	ctx := context.Background()

	if id, err := conn.InsertEvent(ctx, "Christmas", "2026-12-24", ""); err != nil || id != "g1" {
		t.Fatalf("all-day insert: %q, %v", id, err)
	}
	if _, err := conn.InsertEvent(ctx, "Dinner", "2026-12-31", "23:30"); err != nil {
		t.Fatalf("timed insert: %v", err)
	}
	allDay, _ := json.Marshal(fake.inserted[0])
	timed, _ := json.Marshal(fake.inserted[1])
	if !strings.Contains(string(allDay), `"end":{"date":"2026-12-25"}`) {
		t.Errorf("all-day event should end the next day (exclusive): %s", allDay)
	}
	// One hour long, crossing midnight into the new year, in the calendar's zone.
	if !strings.Contains(string(timed), `"end":{"dateTime":"2027-01-01T00:30:00","timeZone":"Europe/Prague"}`) {
		t.Errorf("timed event: %s", timed)
	}

	if err := conn.DeleteEvent(ctx, "g1"); err != nil {
		t.Errorf("delete: %v", err)
	}
	if err := conn.DeleteEvent(ctx, "already-gone"); err != nil {
		t.Errorf("deleting an event Google no longer has should count as done: %v", err)
	}
}

func TestDisconnectRevokesAndForgets(t *testing.T) {
	conn, fake, dir := setup(t)
	connect(t, conn, fake)
	if err := conn.Disconnect(context.Background()); err != nil {
		t.Fatal(err)
	}
	if conn.Connected() || fake.revokes != 1 {
		t.Errorf("connected=%v revokes=%d", conn.Connected(), fake.revokes)
	}
	if _, err := os.Stat(filepath.Join(dir, tokenFile)); !os.IsNotExist(err) {
		t.Error("token file still there after disconnecting")
	}
}

func TestCleanTitle(t *testing.T) {
	long := strings.Repeat("ž", 300)
	if got := cleanTitle(long); len([]rune(got)) != maxTitle {
		t.Errorf("long title: %d characters, want %d", len([]rune(got)), maxTitle)
	}
	if got := cleanTitle("  a\t\tb \n c "); got != "a b c" {
		t.Errorf("got %q", got)
	}
}
