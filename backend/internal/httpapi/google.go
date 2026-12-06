package httpapi

import (
	"context"
	"crypto/subtle"
	"errors"
	"log/slog"
	"net/http"
	"time"

	"github.com/hospodskej/kaizen/backend/internal/calsync"
	"github.com/hospodskej/kaizen/backend/internal/google"
)

// stateCookie holds the sign-in's state in your browser. The callback must present the
// same value in the URL (from Google) and in this cookie (from your browser): a callback
// started by anyone else, or in another browser, fails. Kaizen also remembers the state
// itself (google.Connection), so a made-up one fails as well.
const stateCookie = "kaizen_google_state"

// registerGoogle adds the Google Calendar routes (see /google in api/http/backend.yaml).
func registerGoogle(mux *http.ServeMux, sync *calsync.Service, conn *google.Connection) {
	mux.HandleFunc("GET /api/v1/google", func(w http.ResponseWriter, _ *http.Request) {
		writeJSON(w, http.StatusOK, sync.Status())
	})

	// Step 1 of signing in: off to Google. The browser follows a link here (a normal page
	// navigation), so the answer is a redirect, not JSON.
	mux.HandleFunc("GET /api/v1/google/connect", func(w http.ResponseWriter, r *http.Request) {
		authURL, state, err := conn.Start()
		if err != nil {
			http.Redirect(w, r, "/?google=not-set-up", http.StatusFound)
			return
		}
		http.SetCookie(w, &http.Cookie{
			Name:     stateCookie,
			Value:    state,
			Path:     "/api/v1/google", // only sent back to these routes
			MaxAge:   600,              // seconds: the sign-in has 10 minutes
			HttpOnly: true,             // invisible to JavaScript
			Secure:   r.TLS != nil,     // over HTTPS, never sent unencrypted
			// Lax: sent when Google's page sends the browser back here (a top-level
			// navigation), but not with requests other sites make in the background.
			SameSite: http.SameSiteLaxMode,
		})
		http.Redirect(w, r, authURL, http.StatusFound)
	})

	// Step 3: Google sends the browser back here with ?state=…&code=… (or ?error=…).
	mux.HandleFunc("GET /api/v1/google/callback", func(w http.ResponseWriter, r *http.Request) {
		// Delete the cookie whatever happens: each sign-in's state works once.
		http.SetCookie(w, &http.Cookie{Name: stateCookie, Path: "/api/v1/google", MaxAge: -1})

		q := r.URL.Query()
		if q.Get("error") != "" { // you pressed "Cancel" on Google's page, for example
			http.Redirect(w, r, "/?google=denied", http.StatusFound)
			return
		}
		cookie, err := r.Cookie(stateCookie)
		// subtle.ConstantTimeCompare takes the same time whatever the inputs, so timing
		// can't reveal how much of a guessed state was right.
		if err != nil || subtle.ConstantTimeCompare([]byte(cookie.Value), []byte(q.Get("state"))) != 1 {
			slog.Warn("google sign-in refused: state doesn't match this browser's")
			http.Redirect(w, r, "/?google=failed", http.StatusFound)
			return
		}
		if err := conn.Finish(r.Context(), q.Get("state"), q.Get("code")); err != nil {
			slog.Warn("google sign-in failed", "error", err)
			http.Redirect(w, r, "/?google=failed", http.StatusFound)
			return
		}
		// First sync in the background, so the browser doesn't wait for it. It gets its
		// own context: the request's ends as soon as this handler returns.
		go func() {
			ctx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
			defer cancel()
			if err := sync.Sync(ctx); err != nil {
				slog.Warn("first google calendar sync failed", "error", err)
			}
		}()
		http.Redirect(w, r, "/?google=connected", http.StatusFound)
	})

	mux.HandleFunc("POST /api/v1/google/sync", func(w http.ResponseWriter, r *http.Request) {
		err := sync.Sync(r.Context())
		switch {
		case errors.Is(err, google.ErrNotConnected):
			writeError(w, http.StatusConflict, "Google Calendar isn't connected")
		case err != nil:
			writeError(w, http.StatusBadGateway, "Google Calendar couldn't be reached: try again")
		default:
			writeJSON(w, http.StatusOK, sync.Status())
		}
	})

	mux.HandleFunc("DELETE /api/v1/google", func(w http.ResponseWriter, r *http.Request) {
		if err := sync.Disconnect(r.Context()); err != nil {
			slog.Error("google disconnect", "error", err)
			writeError(w, http.StatusInternalServerError, "could not disconnect")
			return
		}
		w.WriteHeader(http.StatusNoContent)
	})
}
