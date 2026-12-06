package httpapi

import (
	"net/http"
	"strings"
	"unicode/utf8"

	"github.com/hospodskej/kaizen/backend/internal/commands"
)

// maxCommandLength is the CommandRequest schema's maxLength, in characters.
const maxCommandLength = 500

// commandRequest mirrors the CommandRequest schema in api/http/backend.yaml.
type commandRequest struct {
	Input string `json:"input"`
}

// commandsHandler handles POST /api/v1/commands: check the request, run the command,
// send back the reply. The command logic itself lives in package commands.
func commandsHandler(runner *commands.Runner) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		var req commandRequest
		if !decodeJSON(w, r, &req) { // strict JSON decoding, see json.go
			return
		}
		if strings.TrimSpace(req.Input) == "" {
			writeError(w, http.StatusBadRequest, "input must not be blank")
			return
		}
		// len() counts bytes; RuneCountInString counts characters ("runes"), which is
		// what the contract's maxLength means. "ž" is 2 bytes but 1 character.
		if utf8.RuneCountInString(req.Input) > maxCommandLength {
			writeError(w, http.StatusBadRequest, "input must be at most 500 characters")
			return
		}
		writeJSON(w, http.StatusOK, runner.Run(r.Context(), req.Input))
	}
}
