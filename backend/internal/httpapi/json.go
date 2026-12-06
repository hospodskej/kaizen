package httpapi

import (
	"encoding/json"
	"errors"
	"io"
	"mime"
	"net/http"
)

// maxBodyBytes caps every request body: nothing in this API needs more, and it stops
// anyone from making the server read megabytes of junk.
const maxBodyBytes = 4096

// decodeJSON reads the request body into dst, strictly:
//   - Content-Type must be application/json. Besides being what the contract says, this
//     is a security measure: a hostile web page can make your browser send a cross-site
//     form POST, but never with this content type unless the server allows it (it doesn't).
//   - At most maxBodyBytes.
//   - Exactly one JSON object, with no fields dst doesn't know: {"title": "x", "admin":
//     true} is rejected rather than half-understood.
//
// On failure it has already written the error response; callers just return.
// `dst any` accepts a pointer to any struct, which encoding/json then fills in.
func decodeJSON(w http.ResponseWriter, r *http.Request, dst any) bool {
	// ParseMediaType also accepts "application/json; charset=utf-8".
	mediaType, _, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if err != nil || mediaType != "application/json" {
		writeError(w, http.StatusUnsupportedMediaType, "Content-Type must be application/json")
		return false
	}

	// MaxBytesReader stops reading (and fails the decode) after maxBodyBytes bytes.
	dec := json.NewDecoder(http.MaxBytesReader(w, r.Body, maxBodyBytes))
	dec.DisallowUnknownFields()
	if err := dec.Decode(dst); err != nil {
		writeError(w, http.StatusBadRequest, "body must be a JSON object matching the API contract")
		return false
	}
	// Exactly one JSON value: anything after it (a second object, junk) is an error.
	// io.EOF ("end of file") means the body ended where it should.
	if err := dec.Decode(&struct{}{}); !errors.Is(err, io.EOF) {
		writeError(w, http.StatusBadRequest, "body must contain a single JSON object")
		return false
	}
	return true
}

// writeJSON sends v as a JSON response. `any` means "a value of any type".
func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v) // _ deliberately ignores the (unhelpful here) error
}

// writeError sends the contract's Error schema: {"error": "..."}.
func writeError(w http.ResponseWriter, status int, message string) {
	writeJSON(w, status, map[string]string{"error": message})
}
