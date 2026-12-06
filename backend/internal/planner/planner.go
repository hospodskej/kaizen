// Package planner holds the personal planner's data: tasks (a to-do list) and calendar
// events. It validates everything that comes in and stores it in a JSON file (store.go).
//
// Like package commands, this knows nothing about HTTP: httpapi decodes requests and
// calls these functions, so the rules here are easy to test on their own.
package planner

import (
	"errors"
	"fmt"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"
)

// Limits. They match api/http/backend.yaml, and they keep a bug or a flood of requests
// from growing the data file without bound.
const (
	MaxTitleLength = 200  // characters
	MaxItems       = 1000 // tasks, and separately events
)

// Task mirrors the Task schema in api/http/backend.yaml. `omitempty` leaves a field out
// of the JSON when it's empty, so a task without a due date has no "due" key at all.
type Task struct {
	ID        string    `json:"id"`
	Title     string    `json:"title"`
	Done      bool      `json:"done"`
	Due       string    `json:"due,omitempty"` // YYYY-MM-DD, or "" for none
	CreatedAt time.Time `json:"createdAt"`
}

// NewTask is what a client sends to create a task (the NewTask schema).
type NewTask struct {
	Title string `json:"title"`
	Due   string `json:"due"`
}

// TaskUpdate changes only the fields that are present. They're *pointers* (*string,
// *bool): nil means "not sent, leave it alone", which a plain bool couldn't express
// (its zero value, false, is also a real value).
type TaskUpdate struct {
	Title *string `json:"title"`
	Done  *bool   `json:"done"`
}

// Event mirrors the Event schema.
type Event struct {
	ID    string `json:"id"`
	Title string `json:"title"`
	Date  string `json:"date"`           // YYYY-MM-DD
	Time  string `json:"time,omitempty"` // HH:MM (24 h), or "" for all day
	// GoogleID links the event to its copy in Google Calendar ("" = not synced, yet or
	// ever). FromGoogle marks events that were made in Google rather than in Kaizen.
	GoogleID   string `json:"googleId,omitempty"`
	FromGoogle bool   `json:"fromGoogle,omitempty"`
}

// RemoteEvent is an event as another calendar (Google) has it, for MergeRemote.
type RemoteEvent struct {
	ID    string // the other calendar's id for it
	Title string
	Date  string
	Time  string
}

// NewEvent is what a client sends to create an event.
type NewEvent struct {
	Title string `json:"title"`
	Date  string `json:"date"`
	Time  string `json:"time"`
}

// *Sentinel errors*: fixed error values callers can recognise with errors.Is, whatever
// extra detail was wrapped around them. httpapi turns them into HTTP status codes.
var (
	ErrInvalid  = errors.New("invalid")
	ErrNotFound = errors.New("not found")
	ErrLimit    = errors.New("limit reached")
)

// invalid builds an error that is errors.Is(err, ErrInvalid) and carries a message for
// people. %w *wraps* ErrInvalid inside the new error; the message reads naturally:
// "invalid: title must not be blank".
func invalid(format string, args ...any) error {
	// args ...any is a *variadic* parameter: any number of values, received as a slice.
	return fmt.Errorf("%w: "+format, append([]any{ErrInvalid}, args...)...)
}

// cleanTitle trims a title and checks it: not blank, not too long, no control characters
// (newlines, tabs, invisible codes), which have no place in a one-line title.
func cleanTitle(title string) (string, error) {
	title = strings.TrimSpace(title)
	switch {
	case title == "":
		return "", invalid("title must not be blank")
	case utf8.RuneCountInString(title) > MaxTitleLength:
		return "", invalid("title must be at most %d characters", MaxTitleLength)
	case strings.IndexFunc(title, unicode.IsControl) >= 0:
		return "", invalid("title must be a single line of text")
	}
	return title, nil
}

// checkDate accepts a calendar date written YYYY-MM-DD, like "2026-12-24".
func checkDate(date string) error {
	// Go formats dates by example: "2006-01-02" is the reference date written in the
	// wanted layout. Parsing also rejects impossible dates such as 2026-02-30.
	d, err := time.Parse("2006-01-02", date)
	if err != nil || d.Format("2006-01-02") != date || d.Year() < 1900 || d.Year() > 2200 {
		return invalid("date must be a real date written YYYY-MM-DD, got %q", date)
	}
	return nil
}

// checkTime accepts a 24-hour time written HH:MM, like "18:30".
func checkTime(clock string) error {
	if t, err := time.Parse("15:04", clock); err != nil || t.Format("15:04") != clock {
		return invalid("time must be written HH:MM (24-hour), got %q", clock)
	}
	return nil
}
