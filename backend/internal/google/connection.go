package google

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"sync"
	"time"

	"github.com/hospodskej/kaizen/backend/internal/atomicfile"
)

// tokenFile holds the granted tokens inside the data directory. It's the most sensitive
// file Kaizen has: whoever holds it can edit your calendar. It's private (mode 0600),
// never logged, and deleted (and revoked at Google) on disconnect.
const tokenFile = "google-token.json"

// How long a sign-in may take between leaving for Google and coming back.
const flowLifetime = 10 * time.Minute

var (
	// ErrNotConfigured: no client id/secret, so connecting isn't possible (see the guide).
	ErrNotConfigured = errors.New("google calendar isn't set up: add the client id and secret")
	// ErrNotConnected: set up, but you haven't connected (or access was revoked).
	ErrNotConnected = errors.New("google calendar isn't connected")
	// ErrBadFlow: a callback Kaizen didn't start, or one that took too long.
	ErrBadFlow = errors.New("this sign-in wasn't started here, or expired: try connecting again")
	// ErrMissingScope: you unticked calendar access on Google's consent page.
	ErrMissingScope = errors.New("calendar access wasn't granted: connect again and allow it")
)

// pendingFlow is one sign-in in progress: the PKCE verifier and when it started.
type pendingFlow struct {
	verifier string
	started  time.Time
}

// Connection is Kaizen's link to one Google account. It's safe to use from several
// goroutines at once (the HTTP handlers and the background sync).
type Connection struct {
	cfg  Config
	path string

	mu      sync.Mutex
	token   *Token                 // nil = not connected
	pending map[string]pendingFlow // sign-ins in progress, by state
	now     func() time.Time
	zone    string // the calendar's time zone, looked up once
}

// NewConnection loads a saved token from dataDir, if there is one.
func NewConnection(cfg Config, dataDir string) (*Connection, error) {
	c := &Connection{
		cfg:     cfg.withDefaults(),
		path:    filepath.Join(dataDir, tokenFile),
		pending: map[string]pendingFlow{},
		now:     time.Now,
	}
	raw, err := os.ReadFile(c.path)
	if errors.Is(err, fs.ErrNotExist) {
		return c, nil
	}
	if err != nil {
		return nil, fmt.Errorf("reading the Google token: %w", err)
	}
	var t Token
	if err := json.Unmarshal(raw, &t); err != nil || t.RefreshToken == "" {
		// A broken token file is useless but harmless: treat it as "not connected".
		return c, nil
	}
	c.token = &t
	return c, nil
}

// Configured reports whether a client id and secret are set.
func (c *Connection) Configured() bool { return c.cfg.Configured() }

// Connected reports whether Kaizen holds usable access to a Google Calendar.
func (c *Connection) Connected() bool {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.token != nil
}

// Start begins a sign-in: it returns the Google URL to send the browser to, and the state
// value (the caller also puts it in a cookie, tying the sign-in to this browser).
func (c *Connection) Start() (authURL, state string, err error) {
	if !c.cfg.Configured() {
		return "", "", ErrNotConfigured
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	// Forget stale sign-ins, and keep only a handful: nobody needs more at once.
	for s, flow := range c.pending {
		if c.now().Sub(flow.started) > flowLifetime || len(c.pending) > 5 {
			delete(c.pending, s) // deleting while ranging over a map is allowed in Go
		}
	}
	state = randomString(32)
	verifier, challenge := newVerifier()
	c.pending[state] = pendingFlow{verifier: verifier, started: c.now()}
	return c.cfg.authCodeURL(state, challenge), state, nil
}

// Finish completes a sign-in with the state and code Google sent back, and saves the
// tokens. Each state works once.
func (c *Connection) Finish(ctx context.Context, state, code string) error {
	c.mu.Lock()
	flow, ok := c.pending[state]
	delete(c.pending, state)
	c.mu.Unlock()
	if !ok || code == "" || c.now().Sub(flow.started) > flowLifetime {
		return ErrBadFlow
	}

	t, err := c.cfg.exchange(ctx, code, flow.verifier)
	if err != nil {
		return err
	}
	if !hasScope(t.Scope) {
		_ = c.cfg.revoke(ctx, t.AccessToken) // don't keep access we can't use
		return ErrMissingScope
	}
	if t.RefreshToken == "" {
		return errors.New("google didn't grant offline access: connect again")
	}

	c.mu.Lock()
	defer c.mu.Unlock()
	if err := c.saveLocked(&t); err != nil {
		return err
	}
	c.token = &t
	c.zone = ""
	return nil
}

// Disconnect withdraws the access at Google (best effort: it still disconnects here if
// Google can't be reached) and deletes the saved token.
func (c *Connection) Disconnect(ctx context.Context) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.token != nil {
		_ = c.cfg.revoke(ctx, c.token.RefreshToken)
	}
	c.token = nil
	c.zone = ""
	if err := os.Remove(c.path); err != nil && !errors.Is(err, fs.ErrNotExist) {
		return fmt.Errorf("deleting the Google token: %w", err)
	}
	return nil
}

// accessToken returns a currently valid access token, refreshing it first when it's
// about to expire. If Google says the access was revoked, Kaizen disconnects.
func (c *Connection) accessToken(ctx context.Context, forceRefresh bool) (string, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.token == nil {
		return "", ErrNotConnected
	}
	if !forceRefresh && c.now().Before(c.token.Expiry.Add(-time.Minute)) {
		return c.token.AccessToken, nil
	}
	t, err := c.cfg.refresh(ctx, c.token.RefreshToken)
	if errors.Is(err, ErrRevoked) {
		c.token = nil
		_ = os.Remove(c.path)
		return "", ErrNotConnected
	}
	if err != nil {
		return "", err
	}
	if t.Scope == "" {
		t.Scope = c.token.Scope
	}
	if err := c.saveLocked(&t); err != nil {
		return "", err
	}
	c.token = &t
	return t.AccessToken, nil
}

// saveLocked writes the token file. "Locked" in the name: callers must hold c.mu.
func (c *Connection) saveLocked(t *Token) error {
	if err := os.MkdirAll(filepath.Dir(c.path), 0o700); err != nil {
		return err
	}
	raw, err := json.Marshal(t)
	if err != nil {
		return err
	}
	return atomicfile.Write(c.path, raw)
}
