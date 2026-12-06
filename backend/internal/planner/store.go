package planner

import (
	"cmp"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"slices"
	"sync"
	"time"
)

// fileName is the data file inside the data directory.
const fileName = "planner.json"

// fileData is the file's layout. Version lets a future release recognise and convert
// older files instead of misreading them.
type fileData struct {
	Version int     `json:"version"`
	Tasks   []Task  `json:"tasks"`
	Events  []Event `json:"events"`
}

// Store keeps the planner in memory and saves every change to a JSON file.
//
// A JSON file is plenty for one person's planner and needs nothing beyond Go's standard
// library. If it ever outgrows that, only this file has to change: the methods stay.
type Store struct {
	// mu is a *mutex* (mutual exclusion lock). The HTTP server handles requests
	// concurrently, in separate goroutines; mu makes sure only one of them reads or
	// changes the data at a time, so two requests can't interleave and corrupt it.
	mu    sync.Mutex
	path  string
	data  fileData
	limit int              // MaxItems; tests lower it
	now   func() time.Time // the clock; tests replace it
}

// Open loads the planner from dir, creating the directory if needed. A missing file is
// fine (a fresh start); an unreadable or corrupt one is an error, never silently
// replaced: that would throw away your data.
func Open(dir string) (*Store, error) {
	// 0o700: only the owner may read, write or enter the directory (an octal number:
	// owner/group/others, 7 = read+write+execute, 0 = nothing).
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return nil, fmt.Errorf("creating data directory: %w", err)
	}
	s := &Store{
		path:  filepath.Join(dir, fileName),
		data:  fileData{Version: 1, Tasks: []Task{}, Events: []Event{}},
		limit: MaxItems,
		now:   time.Now,
	}
	raw, err := os.ReadFile(s.path)
	if errors.Is(err, fs.ErrNotExist) {
		return s, nil
	}
	if err != nil {
		return nil, fmt.Errorf("reading %s: %w", s.path, err)
	}
	if err := json.Unmarshal(raw, &s.data); err != nil {
		return nil, fmt.Errorf("%s is not valid planner data (fix or move it away): %w", s.path, err)
	}
	return s, nil
}

// Tasks returns every task. It returns a copy (slices.Clone), so callers can't change
// the store's data behind the mutex's back.
func (s *Store) Tasks() []Task {
	s.mu.Lock()
	defer s.mu.Unlock()
	return slices.Clone(s.data.Tasks)
}

// AddTask validates and stores a new task.
func (s *Store) AddTask(in NewTask) (Task, error) {
	title, err := cleanTitle(in.Title)
	if err != nil {
		return Task{}, err
	}
	if in.Due != "" {
		if err := checkDate(in.Due); err != nil {
			return Task{}, err
		}
	}

	s.mu.Lock()
	defer s.mu.Unlock()
	if len(s.data.Tasks) >= s.limit {
		return Task{}, fmt.Errorf("%w: at most %d tasks", ErrLimit, s.limit)
	}
	task := Task{ID: newID(), Title: title, Due: in.Due, CreatedAt: s.now().UTC()}
	// Build the new list, save it, and only then make it current: if saving fails, the
	// store still matches the file.
	tasks := append(slices.Clone(s.data.Tasks), task)
	if err := s.save(tasks, s.data.Events); err != nil {
		return Task{}, err
	}
	s.data.Tasks = tasks
	return task, nil
}

// UpdateTask changes the fields present in up.
func (s *Store) UpdateTask(id string, up TaskUpdate) (Task, error) {
	var title string
	if up.Title != nil { // nil = the client didn't send a title
		var err error
		if title, err = cleanTitle(*up.Title); err != nil { // *p reads the value p points to
			return Task{}, err
		}
	}

	s.mu.Lock()
	defer s.mu.Unlock()
	i := slices.IndexFunc(s.data.Tasks, func(t Task) bool { return t.ID == id })
	if i < 0 {
		return Task{}, ErrNotFound
	}
	tasks := slices.Clone(s.data.Tasks)
	if up.Title != nil {
		tasks[i].Title = title
	}
	if up.Done != nil {
		tasks[i].Done = *up.Done
	}
	if err := s.save(tasks, s.data.Events); err != nil {
		return Task{}, err
	}
	s.data.Tasks = tasks
	return tasks[i], nil
}

// DeleteTask removes a task.
func (s *Store) DeleteTask(id string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	i := slices.IndexFunc(s.data.Tasks, func(t Task) bool { return t.ID == id })
	if i < 0 {
		return ErrNotFound
	}
	tasks := slices.Delete(slices.Clone(s.data.Tasks), i, i+1)
	if err := s.save(tasks, s.data.Events); err != nil {
		return err
	}
	s.data.Tasks = tasks
	return nil
}

// Events returns every event, ordered by date, then time (all-day events first).
func (s *Store) Events() []Event {
	s.mu.Lock()
	defer s.mu.Unlock()
	events := slices.Clone(s.data.Events)
	// SortFunc takes a *comparison function*: negative = a first, positive = b first.
	// cmp.Or picks the first non-zero comparison: by date, and on equal dates by time.
	slices.SortFunc(events, func(a, b Event) int {
		return cmp.Or(cmp.Compare(a.Date, b.Date), cmp.Compare(a.Time, b.Time))
	})
	return events
}

// AddEvent validates and stores a new event.
func (s *Store) AddEvent(in NewEvent) (Event, error) {
	title, err := cleanTitle(in.Title)
	if err != nil {
		return Event{}, err
	}
	if err := checkDate(in.Date); err != nil {
		return Event{}, err
	}
	if in.Time != "" {
		if err := checkTime(in.Time); err != nil {
			return Event{}, err
		}
	}

	s.mu.Lock()
	defer s.mu.Unlock()
	if len(s.data.Events) >= s.limit {
		return Event{}, fmt.Errorf("%w: at most %d events", ErrLimit, s.limit)
	}
	event := Event{ID: newID(), Title: title, Date: in.Date, Time: in.Time}
	events := append(slices.Clone(s.data.Events), event)
	if err := s.save(s.data.Tasks, events); err != nil {
		return Event{}, err
	}
	s.data.Events = events
	return event, nil
}

// DeleteEvent removes an event.
func (s *Store) DeleteEvent(id string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	i := slices.IndexFunc(s.data.Events, func(e Event) bool { return e.ID == id })
	if i < 0 {
		return ErrNotFound
	}
	events := slices.Delete(slices.Clone(s.data.Events), i, i+1)
	if err := s.save(s.data.Tasks, events); err != nil {
		return err
	}
	s.data.Events = events
	return nil
}

// save writes the data to disk *atomically*: into a temporary file first, then renamed
// over the real one. A rename is all-or-nothing, so a crash or full disk mid-write leaves
// the previous file intact instead of a half-written one. Callers hold s.mu.
func (s *Store) save(tasks []Task, events []Event) error {
	raw, err := json.MarshalIndent(fileData{Version: 1, Tasks: tasks, Events: events}, "", "  ")
	if err != nil {
		return err
	}
	tmp, err := os.CreateTemp(filepath.Dir(s.path), ".planner-*.json") // created with mode 0600
	if err != nil {
		return fmt.Errorf("saving planner: %w", err)
	}
	// If anything below fails, don't leave the temporary file behind. (After a successful
	// rename it no longer exists, and Remove just returns an error we ignore.)
	defer os.Remove(tmp.Name())

	if _, err := tmp.Write(raw); err != nil {
		tmp.Close()
		return fmt.Errorf("saving planner: %w", err)
	}
	// Sync asks the operating system to put the bytes on the disk itself, not just in a
	// memory cache, before we rename.
	if err := tmp.Sync(); err != nil {
		tmp.Close()
		return fmt.Errorf("saving planner: %w", err)
	}
	if err := tmp.Close(); err != nil {
		return fmt.Errorf("saving planner: %w", err)
	}
	if err := os.Rename(tmp.Name(), s.path); err != nil {
		return fmt.Errorf("saving planner: %w", err)
	}
	return nil
}

// newID returns 16 random hex characters, e.g. "3f2a9c1e5b7d4a60". crypto/rand gives
// unpredictable numbers (math/rand would be guessable), so ids reveal nothing.
func newID() string {
	b := make([]byte, 8)
	_, _ = rand.Read(b) // crypto/rand.Read never fails on supported systems
	return hex.EncodeToString(b)
}
