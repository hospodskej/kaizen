package httpapi

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestSecurityHeadersOnEveryResponse(t *testing.T) {
	h := NewHandler(Deps{Version: "test", ML: fakeML{}})
	for _, path := range []string{"/api/v1/health", "/api/v1/nope"} {
		rec := httptest.NewRecorder()
		h.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, path, nil))
		// A map from header name to the value it must have.
		want := map[string]string{
			"Content-Security-Policy": contentSecurityPolicy,
			"X-Content-Type-Options":  "nosniff",
			"X-Frame-Options":         "DENY",
			"Referrer-Policy":         "no-referrer",
			"Cache-Control":           "no-store",
		}
		for name, value := range want {
			if got := rec.Header().Get(name); got != value {
				t.Errorf("%s: %s = %q, want %q", path, name, got, value)
			}
		}
		if !strings.Contains(rec.Header().Get("Permissions-Policy"), "camera=()") {
			t.Errorf("%s: Permissions-Policy doesn't switch off the camera", path)
		}
	}
}

func TestCrossOriginProtection(t *testing.T) {
	cases := []struct {
		name     string
		headers  map[string]string
		wantCode int
	}{
		{"our own page", map[string]string{"Sec-Fetch-Site": "same-origin"}, http.StatusOK},
		{"another website", map[string]string{"Sec-Fetch-Site": "cross-site"}, http.StatusForbidden},
		{"a sibling subdomain", map[string]string{"Sec-Fetch-Site": "same-site"}, http.StatusForbidden},
		{"old browser, our origin", map[string]string{"Origin": "http://example.com"}, http.StatusOK},
		{"old browser, other origin", map[string]string{"Origin": "https://evil.example"}, http.StatusForbidden},
		{"old browser, other port", map[string]string{"Origin": "http://example.com:9999"}, http.StatusForbidden},
		{"not a browser (curl, scripts)", map[string]string{}, http.StatusOK},
	}
	h := NewHandler(Deps{Version: "test", ML: fakeML{}})
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			// httptest.NewRequest addresses example.com, so that's "our" host here.
			req := httptest.NewRequest(http.MethodPost, "/api/v1/commands", strings.NewReader(`{"input":"help"}`))
			req.Header.Set("Content-Type", "application/json")
			for name, value := range tc.headers {
				req.Header.Set(name, value)
			}
			rec := httptest.NewRecorder()
			h.ServeHTTP(rec, req)
			if rec.Code != tc.wantCode {
				t.Errorf("HTTP %d, want %d (%s)", rec.Code, tc.wantCode, rec.Body.String())
			}
		})
	}
}

func TestReadsAreNeverBlockedAsCrossOrigin(t *testing.T) {
	// Reading is harmless, and other sites can't see the answer anyway (browsers' same-origin
	// policy), so GETs pass even when marked cross-site.
	h := NewHandler(Deps{Version: "test", ML: fakeML{}})
	req := httptest.NewRequest(http.MethodGet, "/api/v1/health", nil)
	req.Header.Set("Sec-Fetch-Site", "cross-site")
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	if rec.Code != http.StatusOK {
		t.Errorf("HTTP %d, want 200", rec.Code)
	}
}
