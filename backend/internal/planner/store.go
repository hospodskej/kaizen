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

	"github.com/hospodskej/kaizen/backend/internal/atomicfile"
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

// Event returns one event by id.
func (s *Store) Event(id string) (Event, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	i := slices.IndexFunc(s.data.Events, func(e Event) bool { return e.ID == id })
	if i < 0 {
		return Event{}, false
	}
	return s.data.Events[i], true
}

// Unlinked returns the events not yet in Google Calendar, to send there.
func (s *Store) Unlinked() []Event {
	s.mu.Lock()
	defer s.mu.Unlock()
	var out []Event
	for _, e := range s.data.Events {
		if e.GoogleID == "" {
			out = append(out, e)
		}
	}
	return out
}

// Link records that event `id` now also exists in Google Calendar as `googleID`.
func (s *Store) Link(id, googleID string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	i := slices.IndexFunc(s.data.Events, func(e Event) bool { return e.ID == id })
	if i < 0 {
		return ErrNotFound // deleted in the meantime
	}
	events := slices.Clone(s.data.Events)
	events[i].GoogleID = googleID
	if err := s.save(s.data.Tasks, events); err != nil {
		return err
	}
	s.data.Events = events
	return nil
}

// MergeRemote brings the planner in line with what Google Calendar holds between the
// dates from and to (inclusive), which is exactly what `remote` lists:
//   - linked events: updated from Google, or removed if Google no longer has them;
//   - unlinked events (not sent yet) that match a Google event exactly (same title,
//     date and time) get linked to it instead of being sent again, which prevents
//     duplicates after reconnecting;
//   - Google events Kaizen doesn't have yet are added.
//
// Events outside the window, and unlinked ones, are never removed.
func (s *Store) MergeRemote(from, to string, remote []RemoteEvent) error {
	s.mu.Lock()
	defer s.mu.Unlock()

	byID := make(map[string]RemoteEvent, len(remote))
	for _, r := range remote {
		byID[r.ID] = r
	}
	claimed := map[string]bool{} // Google ids already matched to a Kaizen event
	inWindow := func(date string) bool { return date >= from && date <= to }

	events := make([]Event, 0, len(s.data.Events)+len(remote))
	for _, e := range s.data.Events {
		if e.GoogleID != "" {
			r, ok := byID[e.GoogleID]
			switch {
			case ok:
				e.Title, e.Date, e.Time = r.Title, r.Date, r.Time
				claimed[r.ID] = true
			case inWindow(e.Date):
				continue // deleted in Google: drop it here too
			}
		}
		events = append(events, e)
	}
	// Link unsent events to identical Google events (a second pass, so linked events
	// above claim theirs first).
	for i, e := range events {
		if e.GoogleID != "" {
			continue
		}
		for _, r := range remote {
			if !claimed[r.ID] && r.Title == e.Title && r.Date == e.Date && r.Time == e.Time {
				events[i].GoogleID = r.ID
				claimed[r.ID] = true
				break
			}
		}
	}
	for _, r := range remote {
		if claimed[r.ID] || len(events) >= s.limit {
			continue
		}
		events = append(events, Event{
			ID: newID(), Title: r.Title, Date: r.Date, Time: r.Time,
			GoogleID: r.ID, FromGoogle: true,
		})
	}
	if err := s.save(s.data.Tasks, events); err != nil {
		return err
	}
	s.data.Events = events
	return nil
}

// ForgetGoogle is for disconnecting: events that came from Google are removed (they're
// Google's), and events made in Kaizen stay, unlinked.
func (s *Store) ForgetGoogle() error {
	s.mu.Lock()
	defer s.mu.Unlock()
	var events []Event
	for _, e := range s.data.Events {
		if e.FromGoogle {
			continue
		}
		e.GoogleID = ""
		events = append(events, e)
	}
	if events == nil {
		events = []Event{} // keep "events": [] in the file and the API, never null
	}
	if err := s.save(s.data.Tasks, events); err != nil {
		return err
	}
	s.data.Events = events
	return nil
}

// save writes the data to disk, never leaving a half-written file (see atomicfile).
// Callers hold s.mu.
func (s *Store) save(tasks []Task, events []Event) error {
	raw, err := json.MarshalIndent(fileData{Version: 1, Tasks: tasks, Events: events}, "", "  ")
	if err != nil {
		return err
	}
	return atomicfile.Write(s.path, raw)
}

// newID returns 16 random hex characters, e.g. "3f2a9c1e5b7d4a60". crypto/rand gives
// unpredictable numbers (math/rand would be guessable), so ids reveal nothing.
func newID() string {
	b := make([]byte, 8)
	_, _ = rand.Read(b) // crypto/rand.Read never fails on supported systems
	return hex.EncodeToString(b)
}
