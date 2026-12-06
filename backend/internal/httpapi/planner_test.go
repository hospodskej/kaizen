package httpapi

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/hospodskej/kaizen/backend/internal/planner"
)

// plannerHandler builds the full router with a real planner stored in a temporary
// directory, so these tests exercise everything from HTTP down to the file.
func plannerHandler(t *testing.T) http.Handler {
	t.Helper()
	store, err := planner.Open(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	return NewHandler(Deps{Version: "test", ML: fakeML{}, Planner: store})
}

// call sends one request and returns the status code and the decoded JSON body (nil
// when there's no body, as for 204 No Content).
func call(t *testing.T, h http.Handler, method, path, body string) (int, map[string]any) {
	t.Helper()
	req := httptest.NewRequest(method, path, strings.NewReader(body))
	if body != "" {
		req.Header.Set("Content-Type", "application/json")
	}
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	var reply map[string]any
	if rec.Body.Len() > 0 {
		if err := json.Unmarshal(rec.Body.Bytes(), &reply); err != nil {
			t.Fatalf("%s %s: response is not JSON: %s", method, path, rec.Body.String())
		}
	}
	return rec.Code, reply
}

func TestTaskLifecycle(t *testing.T) {
	h := plannerHandler(t)

	code, task := call(t, h, "POST", "/api/v1/tasks", `{"title": "Book the dentist", "due": "2026-12-24"}`)
	if code != http.StatusCreated || task["title"] != "Book the dentist" || task["done"] != false {
		t.Fatalf("create: HTTP %d %v", code, task)
	}
	id, _ := task["id"].(string)

	code, task = call(t, h, "PATCH", "/api/v1/tasks/"+id, `{"done": true}`)
	if code != http.StatusOK || task["done"] != true || task["due"] != "2026-12-24" {
		t.Fatalf("mark done: HTTP %d %v", code, task)
	}

	code, list := call(t, h, "GET", "/api/v1/tasks", "")
	tasks, _ := list["tasks"].([]any)
	if code != http.StatusOK || len(tasks) != 1 {
		t.Fatalf("list: HTTP %d %v", code, list)
	}

	if code, _ := call(t, h, "DELETE", "/api/v1/tasks/"+id, ""); code != http.StatusNoContent {
		t.Fatalf("delete: HTTP %d", code)
	}
	if code, _ := call(t, h, "DELETE", "/api/v1/tasks/"+id, ""); code != http.StatusNotFound {
		t.Errorf("second delete: HTTP %d, want 404", code)
	}
}

func TestEventLifecycle(t *testing.T) {
	h := plannerHandler(t)
	code, event := call(t, h, "POST", "/api/v1/events", `{"title": "Gym, legs", "date": "2026-12-08", "time": "18:30"}`)
	if code != http.StatusCreated || event["time"] != "18:30" {
		t.Fatalf("create: HTTP %d %v", code, event)
	}
	code, list := call(t, h, "GET", "/api/v1/events", "")
	if events, _ := list["events"].([]any); code != http.StatusOK || len(events) != 1 {
		t.Fatalf("list: HTTP %d %v", code, list)
	}
	id, _ := event["id"].(string)
	if code, _ := call(t, h, "DELETE", "/api/v1/events/"+id, ""); code != http.StatusNoContent {
		t.Errorf("delete: HTTP %d", code)
	}
}

func TestEmptyListsAreArrays(t *testing.T) {
	// A fresh planner must answer {"tasks": []}, not {"tasks": null}: the contract says
	// array, and clients shouldn't have to special-case null.
	h := plannerHandler(t)
	for _, path := range []string{"/api/v1/tasks", "/api/v1/events"} {
		req := httptest.NewRequest("GET", path, nil)
		rec := httptest.NewRecorder()
		h.ServeHTTP(rec, req)
		if body := rec.Body.String(); !strings.Contains(body, "[]") {
			t.Errorf("%s: %s, want an empty array", path, body)
		}
	}
}

func TestBadPlannerRequests(t *testing.T) {
	h := plannerHandler(t)
	cases := []struct {
		name, method, path, body string
		want                     int
	}{
		{"blank title", "POST", "/api/v1/tasks", `{"title": "  "}`, http.StatusBadRequest},
		{"impossible due date", "POST", "/api/v1/tasks", `{"title": "x", "due": "2026-02-30"}`, http.StatusBadRequest},
		{"unknown field", "POST", "/api/v1/tasks", `{"title": "x", "owner": "admin"}`, http.StatusBadRequest},
		{"bad event time", "POST", "/api/v1/events", `{"title": "x", "date": "2026-12-08", "time": "7pm"}`, http.StatusBadRequest},
		{"missing event date", "POST", "/api/v1/events", `{"title": "x"}`, http.StatusBadRequest},
		// (Paths with ".." never reach a handler: ServeMux cleans them and redirects first.)
		{"malformed id", "PATCH", "/api/v1/tasks/not-an-id", `{"done": true}`, http.StatusNotFound},
		{"unknown id", "PATCH", "/api/v1/tasks/0123456789abcdef", `{"done": true}`, http.StatusNotFound},
		{"uppercase id", "DELETE", "/api/v1/events/0123456789ABCDEF", "", http.StatusNotFound},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			code, reply := call(t, h, tc.method, tc.path, tc.body)
			if code != tc.want {
				t.Errorf("HTTP %d, want %d (%v)", code, tc.want, reply)
			}
			if msg, _ := reply["error"].(string); msg == "" {
				t.Errorf("want an {\"error\": ...} body, got %v", reply)
			}
		})
	}
}

func TestPlannerRejectsCrossSiteChanges(t *testing.T) {
	h := plannerHandler(t)
	req := httptest.NewRequest("POST", "/api/v1/tasks", strings.NewReader(`{"title": "planted"}`))
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Sec-Fetch-Site", "cross-site")
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	if rec.Code != http.StatusForbidden {
		t.Errorf("HTTP %d, want 403", rec.Code)
	}
}

func TestTodoCommandReachesThePlanner(t *testing.T) {
	h := plannerHandler(t)
	code, reply := call(t, h, "POST", "/api/v1/commands", `{"input": "todo water the plants"}`)
	if code != http.StatusOK || reply["kind"] != "output" {
		t.Fatalf("HTTP %d %v", code, reply)
	}
	_, list := call(t, h, "GET", "/api/v1/tasks", "")
	if tasks, _ := list["tasks"].([]any); len(tasks) != 1 {
		t.Errorf("tasks after the todo command: %v", list)
	}
}
