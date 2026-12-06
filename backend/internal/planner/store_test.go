package planner

import (
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// open creates a Store in a fresh temporary directory (deleted after the test) with a
// fixed clock, so results don't depend on when the test runs.
func open(t *testing.T) (*Store, string) {
	t.Helper()
	dir := t.TempDir()
	s, err := Open(dir)
	if err != nil {
		t.Fatalf("Open: %v", err)
	}
	s.now = func() time.Time { return time.Date(2026, 12, 6, 10, 0, 0, 0, time.UTC) }
	return s, dir
}

func TestTasksSurviveARestart(t *testing.T) {
	s, dir := open(t)
	task, err := s.AddTask(NewTask{Title: "  Book the dentist  ", Due: "2026-12-24"})
	if err != nil {
		t.Fatalf("AddTask: %v", err)
	}
	if task.Title != "Book the dentist" || len(task.ID) != 16 {
		t.Errorf("unexpected task %+v", task)
	}

	reopened, err := Open(dir) // a fresh Store reading the same file, as after a restart
	if err != nil {
		t.Fatalf("reopen: %v", err)
	}
	got := reopened.Tasks()
	if len(got) != 1 || got[0] != task {
		t.Errorf("after reopening: %+v, want [%+v]", got, task)
	}
}

func TestDataFileIsPrivate(t *testing.T) {
	s, dir := open(t)
	if _, err := s.AddTask(NewTask{Title: "secret"}); err != nil {
		t.Fatal(err)
	}
	info, err := os.Stat(filepath.Join(dir, fileName))
	if err != nil {
		t.Fatal(err)
	}
	// Perm() is the permission bits; 0o600 = only the owner can read and write.
	if perm := info.Mode().Perm(); perm != 0o600 {
		t.Errorf("file permissions %o, want 600", perm)
	}
	// No temporary files left behind.
	entries, _ := os.ReadDir(dir)
	if len(entries) != 1 {
		t.Errorf("data directory holds %d files, want only %s", len(entries), fileName)
	}
}

func TestCorruptFileIsNotOverwritten(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, fileName)
	if err := os.WriteFile(path, []byte("{not json"), 0o600); err != nil {
		t.Fatal(err)
	}
	if _, err := Open(dir); err == nil {
		t.Fatal("Open accepted a corrupt file")
	}
	if raw, _ := os.ReadFile(path); string(raw) != "{not json" {
		t.Error("the corrupt file was changed")
	}
}

func TestUpdateAndDeleteTask(t *testing.T) {
	s, _ := open(t)
	task, _ := s.AddTask(NewTask{Title: "Run"})
	done, renamed := true, "Run 5 km"

	got, err := s.UpdateTask(task.ID, TaskUpdate{Done: &done}) // & takes a pointer to done
	if err != nil || !got.Done || got.Title != "Run" {
		t.Fatalf("mark done: %+v, %v", got, err)
	}
	got, err = s.UpdateTask(task.ID, TaskUpdate{Title: &renamed})
	if err != nil || got.Title != "Run 5 km" || !got.Done {
		t.Fatalf("rename: %+v, %v (done must stay true)", got, err)
	}
	if err := s.DeleteTask(task.ID); err != nil {
		t.Fatalf("DeleteTask: %v", err)
	}
	if len(s.Tasks()) != 0 {
		t.Error("task still there after delete")
	}
	if err := s.DeleteTask(task.ID); !errors.Is(err, ErrNotFound) {
		t.Errorf("second delete: %v, want ErrNotFound", err)
	}
	if _, err := s.UpdateTask("0123456789abcdef", TaskUpdate{Done: &done}); !errors.Is(err, ErrNotFound) {
		t.Errorf("update of a missing task: %v, want ErrNotFound", err)
	}
}

func TestInvalidInputIsRejected(t *testing.T) {
	s, _ := open(t)
	long := strings.Repeat("ž", MaxTitleLength+1)
	tasks := []NewTask{
		{Title: "   "},
		{Title: long},
		{Title: "two\nlines"},
		{Title: "ok", Due: "2026-02-30"}, // no such day
		{Title: "ok", Due: "24.12.2026"},
		{Title: "ok", Due: "2026-1-5"},
	}
	for _, in := range tasks {
		if _, err := s.AddTask(in); !errors.Is(err, ErrInvalid) {
			t.Errorf("AddTask(%q, due %q): %v, want ErrInvalid", in.Title, in.Due, err)
		}
	}
	events := []NewEvent{
		{Title: "x", Date: ""},
		{Title: "x", Date: "2026-12-08", Time: "25:00"},
		{Title: "x", Date: "2026-12-08", Time: "6:30"},
	}
	for _, in := range events {
		if _, err := s.AddEvent(in); !errors.Is(err, ErrInvalid) {
			t.Errorf("AddEvent(%+v): %v, want ErrInvalid", in, err)
		}
	}
	if len(s.Tasks()) != 0 || len(s.Events()) != 0 {
		t.Error("invalid input was stored")
	}
}

func TestEventsAreSortedByDateAndTime(t *testing.T) {
	s, _ := open(t)
	for _, in := range []NewEvent{
		{Title: "evening", Date: "2026-12-08", Time: "18:30"},
		{Title: "later day", Date: "2026-12-09"},
		{Title: "all day", Date: "2026-12-08"},
		{Title: "morning", Date: "2026-12-08", Time: "07:00"},
	} {
		if _, err := s.AddEvent(in); err != nil {
			t.Fatal(err)
		}
	}
	var order []string
	for _, e := range s.Events() {
		order = append(order, e.Title)
	}
	want := "all day, morning, evening, later day"
	if got := strings.Join(order, ", "); got != want {
		t.Errorf("order %q, want %q", got, want)
	}
}

func TestLimit(t *testing.T) {
	s, _ := open(t)
	s.limit = 2
	for i := 0; i < 2; i++ {
		if _, err := s.AddTask(NewTask{Title: "t"}); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := s.AddTask(NewTask{Title: "one too many"}); !errors.Is(err, ErrLimit) {
		t.Errorf("third task: %v, want ErrLimit", err)
	}
}

// titles lists events as "title@date[ time][ g=googleID][ from google]" for easy comparing.
func titles(events []Event) string {
	var parts []string
	for _, e := range events {
		p := e.Title + "@" + e.Date
		if e.Time != "" {
			p += " " + e.Time
		}
		if e.GoogleID != "" {
			p += " g=" + e.GoogleID
		}
		if e.FromGoogle {
			p += " from google"
		}
		parts = append(parts, p)
	}
	return strings.Join(parts, " | ")
}

func TestMergeRemote(t *testing.T) {
	s, _ := open(t)
	add := func(title, date string) Event {
		e, err := s.AddEvent(NewEvent{Title: title, Date: date})
		if err != nil {
			t.Fatal(err)
		}
		return e
	}
	linked := add("Dentist", "2026-12-10")
	_ = s.Link(linked.ID, "g-dentist")
	gone := add("Cancelled in Google", "2026-12-11")
	_ = s.Link(gone.ID, "g-gone")
	old := add("Long ago", "2025-01-01") // linked, but outside the window
	_ = s.Link(old.ID, "g-old")
	add("Not sent yet", "2026-12-12")
	add("Same as in Google", "2026-12-13")

	err := s.MergeRemote("2026-11-01", "2027-12-31", []RemoteEvent{
		{ID: "g-dentist", Title: "Dentist (moved)", Date: "2026-12-15", Time: "09:00"},
		{ID: "g-twin", Title: "Same as in Google", Date: "2026-12-13"},
		{ID: "g-new", Title: "Made in Google", Date: "2026-12-20"},
	})
	if err != nil {
		t.Fatal(err)
	}
	// Events() sorts by date, then time.
	want := "Long ago@2025-01-01 g=g-old" + // outside the window: untouched
		" | Not sent yet@2026-12-12" + // unsent: kept, still unlinked
		" | Same as in Google@2026-12-13 g=g-twin" + // linked instead of sent twice
		" | Dentist (moved)@2026-12-15 09:00 g=g-dentist" + // updated from Google
		" | Made in Google@2026-12-20 g=g-new from google" // added
	if got := titles(s.Events()); got != want {
		t.Errorf("got  %s\nwant %s", got, want)
	}
	if strings.Contains(titles(s.Events()), "Cancelled in Google") {
		t.Error("an event deleted in Google is still here")
	}
	if len(s.Unlinked()) != 1 {
		t.Errorf("unlinked: %s, want only the unsent one", titles(s.Unlinked()))
	}
}

func TestForgetGoogle(t *testing.T) {
	s, _ := open(t)
	mine, _ := s.AddEvent(NewEvent{Title: "Made in Kaizen", Date: "2026-12-10"})
	_ = s.Link(mine.ID, "g-mine")
	_ = s.MergeRemote("2026-12-01", "2026-12-31", []RemoteEvent{
		{ID: "g-mine", Title: "Made in Kaizen", Date: "2026-12-10"},
		{ID: "g-theirs", Title: "Made in Google", Date: "2026-12-11"},
	})
	if err := s.ForgetGoogle(); err != nil {
		t.Fatal(err)
	}
	if got := titles(s.Events()); got != "Made in Kaizen@2026-12-10" {
		t.Errorf("after disconnecting: %s, want only Kaizen's own event, unlinked", got)
	}
}
