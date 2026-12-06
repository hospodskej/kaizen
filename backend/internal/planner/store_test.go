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
