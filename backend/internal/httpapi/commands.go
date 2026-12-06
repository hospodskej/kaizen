package httpapi

import (
	"encoding/json"
	"errors"
	"io"
	"mime"
	"net/http"
	"strings"
	"unicode/utf8"

	"github.com/hospodskej/kaizen/backend/internal/commands"
)

// Limits from the CommandRequest schema in api/http/backend.yaml, plus a cap on the raw
// body size so nobody can make the server read megabytes of junk.
const (
	maxCommandLength = 500  // characters of input
	maxCommandBody   = 4096 // bytes of request body
)

// commandRequest mirrors the CommandRequest schema in api/http/backend.yaml.
type commandRequest struct {
	Input string `json:"input"`
}

// commandsHandler handles POST /api/v1/commands: check the request, run the command,
// send back the reply. The command logic itself lives in package commands.
func commandsHandler(runner *commands.Runner) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		// Only accept JSON. Besides being what the contract says, this is a security
		// measure: a hostile web page can make your browser send a cross-site POST, but
		// not with Content-Type: application/json unless this server explicitly allows
		// it (it doesn't). ParseMediaType also accepts "application/json; charset=utf-8".
		mediaType, _, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
		if err != nil || mediaType != "application/json" {
			writeError(w, http.StatusUnsupportedMediaType, "Content-Type must be application/json")
			return
		}

		req, err := decodeCommandRequest(w, r)
		if err != nil {
			writeError(w, http.StatusBadRequest, err.Error())
			return
		}
		writeJSON(w, http.StatusOK, runner.Run(r.Context(), req.Input))
	}
}

// decodeCommandRequest reads and validates the JSON body. Returning (value, error) lets
// the handler above stay a short list of steps.
func decodeCommandRequest(w http.ResponseWriter, r *http.Request) (commandRequest, error) {
	// MaxBytesReader stops reading (and fails the decode) after maxCommandBody bytes.
	body := http.MaxBytesReader(w, r.Body, maxCommandBody)
	dec := json.NewDecoder(body)
	dec.DisallowUnknownFields() // {"input": "x", "admin": true} is an error, not ignored

	var req commandRequest
	if err := dec.Decode(&req); err != nil {
		return commandRequest{}, errors.New(`body must be JSON like {"input": "help"}`)
	}
	// Exactly one JSON value: anything after it (a second object, junk) is an error.
	// io.EOF ("end of file") means the body ended where it should.
	if err := dec.Decode(&struct{}{}); !errors.Is(err, io.EOF) {
		return commandRequest{}, errors.New("body must contain a single JSON object")
	}
	if strings.TrimSpace(req.Input) == "" {
		return commandRequest{}, errors.New("input must not be blank")
	}
	// len() counts bytes; RuneCountInString counts characters ("runes"), which is what
	// the contract's maxLength means. "ž" is 2 bytes but 1 character.
	if utf8.RuneCountInString(req.Input) > maxCommandLength {
		return commandRequest{}, errors.New("input must be at most 500 characters")
	}
	return req, nil
}

// writeError sends the contract's Error schema: {"error": "..."}.
func writeError(w http.ResponseWriter, status int, message string) {
	writeJSON(w, status, map[string]string{"error": message})
}
