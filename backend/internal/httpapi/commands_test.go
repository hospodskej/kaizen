package httpapi

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

// post sends one POST /api/v1/commands through the handler in memory and decodes the
// JSON reply into a map.
func post(t *testing.T, contentType, body string) (int, map[string]any) {
	t.Helper()
	h := NewHandler(Deps{Version: "test", ML: fakeML{}})
	req := httptest.NewRequest(http.MethodPost, "/api/v1/commands", strings.NewReader(body))
	req.Header.Set("Content-Type", contentType)
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	var reply map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &reply); err != nil {
		t.Fatalf("response is not JSON: %v (%s)", err, rec.Body.String())
	}
	return rec.Code, reply
}

func TestCommandRuns(t *testing.T) {
	code, reply := post(t, "application/json; charset=utf-8", `{"input": "status"}`)
	if code != http.StatusOK {
		t.Fatalf("HTTP %d, want 200", code)
	}
	lines, _ := reply["lines"].([]any)
	if reply["kind"] != "output" || len(lines) != 1 || lines[0] != "backend ok · version test · ml ok" {
		t.Errorf("unexpected reply %v", reply)
	}
}

func TestUnknownCommandIsStill200(t *testing.T) {
	code, reply := post(t, "application/json", `{"input": "fly"}`)
	if code != http.StatusOK || reply["kind"] != "error" {
		t.Errorf("HTTP %d %v, want 200 with kind error", code, reply)
	}
}

func TestBadCommandRequests(t *testing.T) {
	cases := []struct {
		name        string
		contentType string
		body        string
		wantCode    int
	}{
		{"not JSON content type", "text/plain", `{"input": "help"}`, http.StatusUnsupportedMediaType},
		{"no content type", "", `{"input": "help"}`, http.StatusUnsupportedMediaType},
		{"broken JSON", "application/json", `{"input": `, http.StatusBadRequest},
		{"unknown field", "application/json", `{"input": "help", "admin": true}`, http.StatusBadRequest},
		{"two JSON values", "application/json", `{"input": "help"} {}`, http.StatusBadRequest},
		{"blank input", "application/json", `{"input": "   "}`, http.StatusBadRequest},
		{"missing input", "application/json", `{}`, http.StatusBadRequest},
		{"input too long", "application/json", `{"input": "` + strings.Repeat("ž", 501) + `"}`, http.StatusBadRequest},
		{"body too big", "application/json", `{"input": "` + strings.Repeat("a", 5000) + `"}`, http.StatusBadRequest},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			code, reply := post(t, tc.contentType, tc.body)
			if code != tc.wantCode {
				t.Errorf("HTTP %d, want %d", code, tc.wantCode)
			}
			if msg, _ := reply["error"].(string); msg == "" {
				t.Errorf("want an {\"error\": ...} body, got %v", reply)
			}
		})
	}
}

func TestLongestAllowedInputIsAccepted(t *testing.T) {
	// 500 two-byte characters: 1000 bytes, but exactly at the 500-character limit.
	code, _ := post(t, "application/json", `{"input": "`+strings.Repeat("ž", 500)+`"}`)
	if code != http.StatusOK {
		t.Errorf("HTTP %d, want 200", code)
	}
}
