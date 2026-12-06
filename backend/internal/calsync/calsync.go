// Package calsync keeps the planner's calendar and Google Calendar in step, both ways:
//
//	Google → Kaizen  every few minutes (and on demand) Kaizen reads your Google events
//	                 from a month ago to a year ahead and merges them in (see
//	                 planner.Store.MergeRemote): new ones appear, changed ones update,
//	                 deleted ones disappear.
//	Kaizen → Google  an event you add in Kaizen is created in Google right away; if
//	                 Google can't be reached it's kept and sent at the next sync.
//	                 Deleting a synced event in Kaizen deletes it in Google too.
//
// Without a Google connection everything still works, just locally.
package calsync

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"sync"
	"time"

	"github.com/hospodskej/kaizen/backend/internal/google"
	"github.com/hospodskej/kaizen/backend/internal/planner"
)

// Interval is how often the background sync runs.
const Interval = 5 * time.Minute

// The window of dates kept in sync, relative to today.
const (
	pastDays   = 30
	futureDays = 365
)

// Google is what the sync needs from the Google connection (google.Connection has it;
// tests pass a fake).
type Google interface {
	Configured() bool
	Connected() bool
	ListEvents(ctx context.Context, from, to string) ([]google.RemoteEvent, error)
	InsertEvent(ctx context.Context, title, date, clock string) (string, error)
	DeleteEvent(ctx context.Context, id string) error
	Disconnect(ctx context.Context) error
}

// Status is the connection's state for the web app and the `google` command. It mirrors
// the GoogleStatus schema in api/http/backend.yaml.
type Status struct {
	Configured bool       `json:"configured"`
	Connected  bool       `json:"connected"`
	LastSync   *time.Time `json:"lastSync,omitempty"` // a pointer, so "never" can be nil
	Error      string     `json:"error,omitempty"`    // the last sync problem, if any
}

// Service is the planner's calendar with Google sync on top.
type Service struct {
	store  *planner.Store
	google Google
	now    func() time.Time

	// syncMu makes Google-changing work happen one at a time: a sync and an "add event"
	// running together could otherwise both send the same new event.
	syncMu sync.Mutex

	mu       sync.Mutex // guards the two fields below
	lastSync time.Time
	lastErr  string
}

// New wires the planner store to a Google connection.
func New(store *planner.Store, g Google) *Service {
	return &Service{store: store, google: g, now: time.Now}
}

// Events returns the calendar's events (local and from Google).
func (s *Service) Events() []planner.Event { return s.store.Events() }

// AddEvent saves an event and, when connected, sends it to Google straight away. A
// Google failure doesn't lose the event: it stays saved and the next sync retries.
func (s *Service) AddEvent(ctx context.Context, in planner.NewEvent) (planner.Event, error) {
	event, err := s.store.AddEvent(in)
	if err != nil || !s.google.Connected() {
		return event, err
	}
	s.syncMu.Lock()
	defer s.syncMu.Unlock()
	// A sync may have run while we waited for the lock, found this new event unsent and
	// sent it already. Sending it again would make a duplicate in Google.
	if current, ok := s.store.Event(event.ID); ok && current.GoogleID != "" {
		return current, nil
	}
	ctx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	if gid, err := s.google.InsertEvent(ctx, event.Title, event.Date, event.Time); err != nil {
		s.recordError(err)
	} else if err := s.store.Link(event.ID, gid); err == nil {
		event.GoogleID = gid
	}
	return event, nil
}

// DeleteEvent removes an event; a synced one is deleted in Google first. If Google can't
// be reached it's not deleted here either (the next sync would bring it back anyway),
// and the error says so.
func (s *Service) DeleteEvent(ctx context.Context, id string) error {
	event, ok := s.store.Event(id)
	if !ok {
		return planner.ErrNotFound
	}
	if event.GoogleID != "" && s.google.Connected() {
		s.syncMu.Lock()
		defer s.syncMu.Unlock()
		ctx, cancel := context.WithTimeout(ctx, 10*time.Second)
		defer cancel()
		if err := s.google.DeleteEvent(ctx, event.GoogleID); err != nil {
			s.recordError(err)
			return fmt.Errorf("couldn't delete it in Google Calendar, so it's kept: %w", err)
		}
	}
	return s.store.DeleteEvent(id)
}

// Sync runs one full sync: read Google's events into the planner, then send Kaizen's
// unsent events to Google.
func (s *Service) Sync(ctx context.Context) error {
	if !s.google.Connected() {
		return google.ErrNotConnected
	}
	s.syncMu.Lock()
	defer s.syncMu.Unlock()
	ctx, cancel := context.WithTimeout(ctx, time.Minute)
	defer cancel()

	today := s.now()
	from := today.AddDate(0, 0, -pastDays).Format("2006-01-02")
	to := today.AddDate(0, 0, futureDays).Format("2006-01-02")

	remote, err := s.google.ListEvents(ctx, from, to)
	if err != nil {
		s.recordError(err)
		return err
	}
	converted := make([]planner.RemoteEvent, len(remote))
	for i, r := range remote {
		converted[i] = planner.RemoteEvent{ID: r.ID, Title: r.Title, Date: r.Date, Time: r.Time}
	}
	if err := s.store.MergeRemote(from, to, converted); err != nil {
		s.recordError(err)
		return err
	}

	for _, e := range s.store.Unlinked() {
		gid, err := s.google.InsertEvent(ctx, e.Title, e.Date, e.Time)
		if err != nil {
			s.recordError(err)
			return err // the rest go next time
		}
		if err := s.store.Link(e.ID, gid); err != nil && !errors.Is(err, planner.ErrNotFound) {
			s.recordError(err)
			return err
		}
	}

	s.mu.Lock()
	s.lastSync, s.lastErr = s.now(), ""
	s.mu.Unlock()
	return nil
}

// Disconnect withdraws Google's access and removes Google's events from the planner
// (events made in Kaizen stay).
func (s *Service) Disconnect(ctx context.Context) error {
	s.syncMu.Lock()
	defer s.syncMu.Unlock()
	if err := s.google.Disconnect(ctx); err != nil {
		return err
	}
	s.mu.Lock()
	s.lastSync, s.lastErr = time.Time{}, ""
	s.mu.Unlock()
	return s.store.ForgetGoogle()
}

// Status reports the connection's state.
func (s *Service) Status() Status {
	s.mu.Lock()
	defer s.mu.Unlock()
	st := Status{Configured: s.google.Configured(), Connected: s.google.Connected(), Error: s.lastErr}
	if !s.lastSync.IsZero() {
		last := s.lastSync
		st.LastSync = &last // & takes the address of a value: a pointer to it
	}
	return st
}

// Run syncs now and then every Interval, until ctx is cancelled (the server stopping).
// Run it in its own goroutine: `go service.Run(ctx)`.
func (s *Service) Run(ctx context.Context) {
	ticker := time.NewTicker(Interval) // a *ticker* sends on its channel C every Interval
	defer ticker.Stop()
	for {
		if s.google.Connected() {
			if err := s.Sync(ctx); err != nil && !errors.Is(err, context.Canceled) {
				slog.Warn("google calendar sync failed", "error", err)
			}
		}
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
		}
	}
}

// recordError keeps a short description of the last problem for Status.
func (s *Service) recordError(err error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	switch {
	case errors.Is(err, google.ErrNotConnected):
		s.lastErr = "access was withdrawn: connect again"
	case errors.Is(err, google.ErrUnavailable):
		s.lastErr = "couldn't reach Google Calendar; will retry"
	default:
		s.lastErr = "sync problem; will retry"
	}
}
