package httpapi

import (
	"net/http"
	"strings"
)

// contentSecurityPolicy tells the browser where this page may load things from: only from
// this same server ('self'). If an attacker ever managed to inject HTML into the page, the
// browser would still refuse to run their scripts or send data to their server. Each
// directive limits one kind of resource:
//
//	script-src / style-src / img-src / font-src   files the page may load
//	connect-src         where fetch() may send requests (our own API only)
//	object-src 'none'   no plugins (Flash-era <object>/<embed>)
//	base-uri 'none'     no <base> tag that could redirect relative links
//	form-action 'self'  forms may only submit back to us
//	frame-ancestors     no other site may show this page inside a frame (clickjacking)
const contentSecurityPolicy = "default-src 'self'; script-src 'self'; style-src 'self'; " +
	"img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; " +
	"base-uri 'none'; form-action 'self'; frame-ancestors 'none'"

// permissionsPolicy switches off powerful browser features the app doesn't use, so a bug
// (or an injected script) can't use them either. Empty parentheses = allowed for nobody.
const permissionsPolicy = "camera=(), microphone=(), geolocation=(), payment=(), usb=(), " +
	"serial=(), bluetooth=(), interest-cohort=()"

// withSecurityHeaders is *middleware*: a handler that wraps another handler to add
// behaviour to every response. Here: headers that make browsers stricter with this site.
func withSecurityHeaders(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		h := w.Header()
		h.Set("Content-Security-Policy", contentSecurityPolicy)
		h.Set("Permissions-Policy", permissionsPolicy)
		h.Set("X-Content-Type-Options", "nosniff")         // trust our Content-Type, don't guess
		h.Set("X-Frame-Options", "DENY")                   // frame-ancestors for older browsers
		h.Set("Referrer-Policy", "no-referrer")            // don't leak our URLs to other sites
		h.Set("Cross-Origin-Opener-Policy", "same-origin") // isolate us from pages that open us
		h.Set("Cross-Origin-Resource-Policy", "same-origin")
		if strings.HasPrefix(r.URL.Path, "/api/") {
			// API answers will contain personal data: never store them in any cache.
			h.Set("Cache-Control", "no-store")
		}
		next.ServeHTTP(w, r)
	})
}

// withCrossOriginProtection rejects requests that change things (POST, PUT, DELETE...)
// when a browser says they come from another website. This blocks *CSRF* (cross-site
// request forgery): a malicious page making your browser call this API behind your back.
//
// It uses Go's standard http.CrossOriginProtection, which reads two headers browsers add:
//   - Sec-Fetch-Site: "same-origin" for our own page, "cross-site" for other websites,
//     "none" when you typed the address yourself. Sent by all current browsers.
//   - Origin: the site that made the request, e.g. "http://127.0.0.1:8080", compared with
//     the address the request was sent to. The fallback for older browsers.
//
// GET, HEAD and OPTIONS always pass: they only read, and this API keeps it that way.
// Requests with neither header don't come from a browser page (curl, scripts, devices),
// so CSRF doesn't apply to them; authentication will guard those once it exists.
func withCrossOriginProtection(next http.Handler) http.Handler {
	protection := http.NewCrossOriginProtection()
	// Answer rejections in the contract's JSON error format instead of plain text.
	protection.SetDenyHandler(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		writeError(w, http.StatusForbidden, "cross-origin request rejected")
	}))
	return protection.Handler(next)
}
