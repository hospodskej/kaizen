package calsync

import (
	"context"
	"errors"
	"fmt"
	"sync"
	"testing"
	"time"

	"github.com/hospodskej/kaizen/backend/internal/google"
	"github.com/hospodskej/kaizen/backend/internal/planner"
)

// fakeGoogle is an in-memory Google Calendar: a map of id → event.
type fakeGoogle struct {
	mu        sync.Mutex
	connected bool
	down      bool // every call fails, like a network outage
	events    map[string]google.RemoteEvent
	next      int
}

func newFake() *fakeGoogle {
	return &fakeGoogle{connected: true, events: map[string]google.RemoteEvent{}}
}

func (f *fakeGoogle) Configured() bool { return true }

func (f *fakeGoogle) Connected() bool {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.connected
}

func (f *fakeGoogle) ListEvents(_ context.Context, from, to string) ([]google.RemoteEvent, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	if f.down {
		return nil, google.ErrUnavailable
	}
	var out []google.RemoteEvent
	for _, e := range f.events {
		if e.Date >= from && e.Date <= to {
			out = append(out, e)
		}
	}
	return out, nil
}

func (f *fakeGoogle) InsertEvent(_ context.Context, title, date, clock string) (string, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	if f.down {
		return "", google.ErrUnavailable
	}
	f.next++
	id := fmt.Sprint("g", f.next)
	f.events[id] = google.RemoteEvent{ID: id, Title: title, Date: date, Time: clock}
	return id, nil
}

func (f *fakeGoogle) DeleteEvent(_ context.Context, id string) error {
	f.mu.Lock()
	defer f.mu.Unlock()
	if f.down {
		return google.ErrUnavailable
	}
	delete(f.events, id)
	return nil
}

func (f *fakeGoogle) Disconnect(context.Context) error {
	f.mu.Lock()
	defer f.mu.Unlock()
	f.connected = false
	return nil
}

func setup(t *testing.T) (*Service, *fakeGoogle) {
	t.Helper()
	store, err := planner.Open(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	fake := newFake()
	s := New(store, fake)
	s.now = func() time.Time { return time.Date(2026, 12, 6, 12, 0, 0, 0, time.UTC) }
	return s, fake
}

func TestAddEventGoesToGoogle(t *testing.T) {
	s, fake := setup(t)
	e, err := s.AddEvent(context.Background(), planner.NewEvent{Title: "Gym", Date: "2026-12-08", Time: "18:30"})
	if err != nil {
		t.Fatal(err)
	}
	if e.GoogleID == "" || fake.events[e.GoogleID].Title != "Gym" {
		t.Errorf("event %+v wasn't created in Google: %v", e, fake.events)
	}
}

func TestAddEventWhileGoogleIsDownIsSentLater(t *testing.T) {
	s, fake := setup(t)
	fake.down = true
	e, err := s.AddEvent(context.Background(), planner.NewEvent{Title: "Gym", Date: "2026-12-08"})
	if err != nil || e.GoogleID != "" {
		t.Fatalf("should be saved locally, unsynced: %+v, %v", e, err)
	}
	if s.Status().Error == "" {
		t.Error("the failure isn't reported in the status")
	}

	fake.down = false
	if err := s.Sync(context.Background()); err != nil {
		t.Fatal(err)
	}
	if len(fake.events) != 1 {
		t.Errorf("Google has %d events after the sync, want 1", len(fake.events))
	}
	st := s.Status()
	if st.Error != "" || st.LastSync == nil {
		t.Errorf("status after a good sync: %+v", st)
	}
}

func TestSyncPullsAndDeletesBothWays(t *testing.T) {
	s, fake := setup(t)
	ctx := context.Background()
	fake.events["x"] = google.RemoteEvent{ID: "x", Title: "Made in Google", Date: "2026-12-20"}
	if err := s.Sync(ctx); err != nil {
		t.Fatal(err)
	}
	events := s.Events()
	if len(events) != 1 || !events[0].FromGoogle {
		t.Fatalf("after pulling: %+v", events)
	}

	// Deleting it in Kaizen deletes it in Google.
	if err := s.DeleteEvent(ctx, events[0].ID); err != nil {
		t.Fatal(err)
	}
	if len(fake.events) != 0 {
		t.Error("still in Google after deleting it in Kaizen")
	}

	// Deleting in Google removes it from Kaizen at the next sync.
	mine, _ := s.AddEvent(ctx, planner.NewEvent{Title: "Mine", Date: "2026-12-21"})
	delete(fake.events, mine.GoogleID)
	if err := s.Sync(ctx); err != nil {
		t.Fatal(err)
	}
	if len(s.Events()) != 0 {
		t.Errorf("deleted in Google but still in Kaizen: %+v", s.Events())
	}
}

func TestDeleteIsRefusedWhenGoogleIsDown(t *testing.T) {
	s, fake := setup(t)
	e, _ := s.AddEvent(context.Background(), planner.NewEvent{Title: "Gym", Date: "2026-12-08"})
	fake.down = true
	if err := s.DeleteEvent(context.Background(), e.ID); !errors.Is(err, google.ErrUnavailable) {
		t.Errorf("got %v, want an ErrUnavailable", err)
	}
	if len(s.Events()) != 1 {
		t.Error("deleted locally although Google still has it")
	}
}

func TestDisconnectKeepsKaizensOwnEvents(t *testing.T) {
	s, fake := setup(t)
	ctx := context.Background()
	_, _ = s.AddEvent(ctx, planner.NewEvent{Title: "Mine", Date: "2026-12-08"})
	fake.events["x"] = google.RemoteEvent{ID: "x", Title: "Google's", Date: "2026-12-09"}
	_ = s.Sync(ctx)

	if err := s.Disconnect(ctx); err != nil {
		t.Fatal(err)
	}
	events := s.Events()
	if len(events) != 1 || events[0].Title != "Mine" || events[0].GoogleID != "" {
		t.Errorf("after disconnecting: %+v", events)
	}
	if st := s.Status(); st.Connected || st.LastSync != nil {
		t.Errorf("status after disconnecting: %+v", st)
	}
}

func TestWithoutGoogleEverythingIsLocal(t *testing.T) {
	s, fake := setup(t)
	fake.connected = false
	e, err := s.AddEvent(context.Background(), planner.NewEvent{Title: "Gym", Date: "2026-12-08"})
	if err != nil || e.GoogleID != "" {
		t.Fatalf("%+v, %v", e, err)
	}
	if err := s.DeleteEvent(context.Background(), e.ID); err != nil {
		t.Fatal(err)
	}
	if err := s.Sync(context.Background()); !errors.Is(err, google.ErrNotConnected) {
		t.Errorf("sync while disconnected: %v, want ErrNotConnected", err)
	}
}

func TestAddEventDuringASyncIsNotSentTwice(t *testing.T) {
	s, fake := setup(t)
	// Play the sync: hold its lock, wait for AddEvent to save the event, then send it
	// to Google and link it, exactly as Sync would, before letting AddEvent continue.
	s.syncMu.Lock()
	done := make(chan planner.Event) // a channel to receive AddEvent's result
	go func() {
		e, _ := s.AddEvent(context.Background(), planner.NewEvent{Title: "Gym", Date: "2026-12-08"})
		done <- e
	}()
	var saved planner.Event
	for len(s.store.Unlinked()) == 0 {
		time.Sleep(time.Millisecond) // wait until it's saved and waiting for the lock
	}
	saved = s.store.Unlinked()[0]
	gid, _ := fake.InsertEvent(context.Background(), saved.Title, saved.Date, saved.Time)
	_ = s.store.Link(saved.ID, gid)
	s.syncMu.Unlock()

	e := <-done // `<-ch` waits for a value from the channel
	if len(fake.events) != 1 || e.GoogleID != gid {
		t.Errorf("Google has %d events (want 1), event %+v", len(fake.events), e)
	}
}
