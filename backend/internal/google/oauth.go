// Package google connects Kaizen to your Google Calendar: signing in with Google
// (OAuth 2.0), keeping the access it grants, and the few Calendar API calls Kaizen needs.
//
// It's written against Google's plain HTTP + JSON interfaces with Go's standard library,
// rather than Google's (large) client libraries, so every step is visible here.
//
// How "Sign in with Google" (OAuth 2.0, authorization code flow) works:
//  1. Kaizen sends your browser to Google with: who's asking (client id), what access it
//     wants (scope), where to come back to (redirect URL), and two one-time secrets.
//  2. You approve on Google's own page. Kaizen never sees your Google password.
//  3. Google sends your browser back to Kaizen with a short-lived *code*.
//  4. Kaizen exchanges the code (plus its client secret) for tokens: an *access token*
//     (works for about an hour) and a *refresh token* (gets new access tokens later).
package google

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"strings"
	"time"
)

// Scope is the only access Kaizen asks for: view and edit *events* on your calendars.
// Not your settings, not other calendars' sharing, nothing else in your Google account.
const Scope = "https://www.googleapis.com/auth/calendar.events"

// Config is the app's registration with Google (from Google Cloud Console) and where
// Google's services are. The URL fields default to Google's real ones; tests point them
// at a fake server.
type Config struct {
	ClientID     string
	ClientSecret string
	RedirectURL  string // must exactly match one registered in Google Cloud Console

	AuthURL   string // where the browser goes to approve
	TokenURL  string // where codes and refresh tokens are exchanged for access tokens
	RevokeURL string // where access is withdrawn on disconnect
	APIURL    string // the Calendar API's base URL

	HTTP *http.Client
}

// Configured reports whether a client id and secret were provided at all.
func (c Config) Configured() bool { return c.ClientID != "" && c.ClientSecret != "" }

// withDefaults fills in Google's real endpoints and a client with a timeout.
func (c Config) withDefaults() Config {
	if c.AuthURL == "" {
		c.AuthURL = "https://accounts.google.com/o/oauth2/v2/auth"
	}
	if c.TokenURL == "" {
		c.TokenURL = "https://oauth2.googleapis.com/token"
	}
	if c.RevokeURL == "" {
		c.RevokeURL = "https://oauth2.googleapis.com/revoke"
	}
	if c.APIURL == "" {
		c.APIURL = "https://www.googleapis.com/calendar/v3"
	}
	if c.HTTP == nil {
		// Never wait forever on Google: a hung connection would hang the sync.
		c.HTTP = &http.Client{Timeout: 15 * time.Second}
	}
	return c
}

// Token is what Google grants. It's saved to disk, so it has JSON names.
type Token struct {
	AccessToken  string    `json:"access_token"`
	RefreshToken string    `json:"refresh_token"`
	Expiry       time.Time `json:"expiry"`
	Scope        string    `json:"scope"`
}

// ErrRevoked means Google no longer accepts the refresh token: you removed Kaizen's
// access in your Google account, or it expired. Connecting again fixes it.
var ErrRevoked = errors.New("google access was revoked")

// randomString returns n random bytes as URL-safe text. crypto/rand makes them
// unguessable, which both one-time secrets below rely on.
func randomString(n int) string {
	b := make([]byte, n)
	_, _ = rand.Read(b) // crypto/rand.Read never fails on supported systems
	return base64.RawURLEncoding.EncodeToString(b)
}

// newVerifier creates the PKCE secret ("Proof Key for Code Exchange"). Google gets only
// its SHA-256 hash (the challenge) at step 1; the verifier itself goes with the code at
// step 4. Someone who intercepts the code can't use it without the verifier.
func newVerifier() (verifier, challenge string) {
	verifier = randomString(32)
	sum := sha256.Sum256([]byte(verifier))
	return verifier, base64.RawURLEncoding.EncodeToString(sum[:]) // sum[:] = the array as a slice
}

// authCodeURL is the Google page to send the browser to (step 1). `state` is a random
// value Kaizen checks when the browser comes back, so a callback Kaizen didn't start
// (e.g. planted by another site) is refused.
func (c Config) authCodeURL(state, challenge string) string {
	q := url.Values{} // url.Values builds a query string with correct escaping
	q.Set("client_id", c.ClientID)
	q.Set("redirect_uri", c.RedirectURL)
	q.Set("response_type", "code")
	q.Set("scope", Scope)
	q.Set("state", state)
	q.Set("code_challenge", challenge)
	q.Set("code_challenge_method", "S256")
	q.Set("access_type", "offline") // ask for a refresh token, to sync while you're away
	q.Set("prompt", "consent")      // always show consent, so Google always sends one
	return c.AuthURL + "?" + q.Encode()
}

// exchange trades the code from Google's callback for tokens (step 4).
func (c Config) exchange(ctx context.Context, code, verifier string) (Token, error) {
	return c.tokenRequest(ctx, url.Values{
		"grant_type":    {"authorization_code"},
		"code":          {code},
		"code_verifier": {verifier},
		"redirect_uri":  {c.RedirectURL},
	})
}

// refresh gets a new access token with the refresh token. Google usually doesn't send a
// new refresh token then, so the old one is kept.
func (c Config) refresh(ctx context.Context, refreshToken string) (Token, error) {
	t, err := c.tokenRequest(ctx, url.Values{
		"grant_type":    {"refresh_token"},
		"refresh_token": {refreshToken},
	})
	if err == nil && t.RefreshToken == "" {
		t.RefreshToken = refreshToken
	}
	return t, err
}

// tokenRequest POSTs a form to Google's token endpoint and reads the answer.
func (c Config) tokenRequest(ctx context.Context, form url.Values) (Token, error) {
	form.Set("client_id", c.ClientID)
	form.Set("client_secret", c.ClientSecret)
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.TokenURL, strings.NewReader(form.Encode()))
	if err != nil {
		return Token{}, err
	}
	req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	resp, err := c.HTTP.Do(req)
	if err != nil {
		return Token{}, fmt.Errorf("contacting Google: %w", err)
	}
	defer resp.Body.Close()

	// An *anonymous struct*: a struct type declared right where it's used, for the one
	// JSON shape the token endpoint returns (successes and errors alike).
	var body struct {
		AccessToken  string `json:"access_token"`
		RefreshToken string `json:"refresh_token"`
		ExpiresIn    int    `json:"expires_in"` // seconds
		Scope        string `json:"scope"`
		Error        string `json:"error"`
	}
	// LimitReader: read at most 1 MB, whatever the server sends.
	if err := json.NewDecoder(io.LimitReader(resp.Body, 1<<20)).Decode(&body); err != nil {
		return Token{}, fmt.Errorf("unreadable answer from Google (HTTP %d)", resp.StatusCode)
	}
	if body.Error == "invalid_grant" {
		return Token{}, ErrRevoked
	}
	if resp.StatusCode != http.StatusOK || body.AccessToken == "" {
		// Only Google's short error code is kept: never tokens or secrets.
		return Token{}, fmt.Errorf("google refused the token request: %s (HTTP %d)", body.Error, resp.StatusCode)
	}
	return Token{
		AccessToken:  body.AccessToken,
		RefreshToken: body.RefreshToken,
		Expiry:       time.Now().Add(time.Duration(body.ExpiresIn) * time.Second),
		Scope:        body.Scope,
	}, nil
}

// revoke tells Google to withdraw the access (on disconnect), so a copy of the token
// that survived somewhere (a backup, say) stops working too.
func (c Config) revoke(ctx context.Context, token string) error {
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.RevokeURL,
		strings.NewReader(url.Values{"token": {token}}.Encode()))
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	resp, err := c.HTTP.Do(req)
	if err != nil {
		return err
	}
	resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("google answered HTTP %d to revoke", resp.StatusCode)
	}
	return nil
}

// hasScope reports whether Google granted the calendar access (you can untick it on the
// consent page; then Kaizen can't sync and says so instead of failing later).
func hasScope(granted string) bool {
	for _, s := range strings.Fields(granted) { // Fields splits on any whitespace
		if s == Scope {
			return true
		}
	}
	return false
}
