package commands

import (
	"context"
	"errors"
	"fmt"
	"slices"
	"strings"
	"testing"
	"time"

	"github.com/hospodskej/kaizen/backend/internal/calsync"
	"github.com/hospodskej/kaizen/backend/internal/planner"
)

// fakeML satisfies MLHealthChecker without any network: it just returns err.
type fakeML struct{ err error }

func (f fakeML) Health(context.Context) error { return f.err }

func TestHelpListsEveryCommand(t *testing.T) {
	r := NewRunner("test", fakeML{}, nil, nil)
	reply := r.Run(context.Background(), "help")
	if reply.Kind != Output {
		t.Fatalf("kind = %q, want output", reply.Kind)
	}
	text := strings.Join(reply.Lines, "\n")
	for _, name := range []string{"help", "status", "todo", "google"} {
		if !strings.Contains(text, name) {
			t.Errorf("help doesn't mention %q:\n%s", name, text)
		}
	}
}

func TestStatus(t *testing.T) {
	// A table-driven test: one row per case.
	cases := []struct {
		name  string
		mlErr error
		want  string
	}{
		{"ml up", nil, "backend ok · version 1.2.3 · ml ok"},
		{"ml down", errors.New("connection refused"), "backend degraded · version 1.2.3 · ml unreachable"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			reply := NewRunner("1.2.3", fakeML{err: tc.mlErr}, nil, nil).Run(context.Background(), "status")
			if reply.Kind != Output || !slices.Equal(reply.Lines, []string{tc.want}) {
				t.Errorf("got %+v, want output %q", reply, tc.want)
			}
		})
	}
}

func TestNamesIgnoreCaseAndSpaces(t *testing.T) {
	reply := NewRunner("test", fakeML{}, nil, nil).Run(context.Background(), "  HeLp ")
	if reply.Kind != Output {
		t.Errorf("kind = %q, want output", reply.Kind)
	}
}

func TestUnknownCommand(t *testing.T) {
	reply := NewRunner("test", fakeML{}, nil, nil).Run(context.Background(), " launch rockets ")
	want := []string{`unknown command "launch rockets". Type help.`}
	if reply.Kind != Error || !slices.Equal(reply.Lines, want) {
		t.Errorf("got %+v, want error %q", reply, want)
	}
}

// fakeBook satisfies TaskBook in memory, without files.
type fakeBook struct{ tasks []planner.Task }

func (b *fakeBook) Tasks() []planner.Task { return b.tasks }

func (b *fakeBook) AddTask(in planner.NewTask) (planner.Task, error) {
	if strings.TrimSpace(in.Title) == "" {
		return planner.Task{}, fmt.Errorf("%w: title must not be blank", planner.ErrInvalid)
	}
	t := planner.Task{ID: fmt.Sprint(len(b.tasks)), Title: in.Title}
	b.tasks = append(b.tasks, t)
	return t, nil
}

func TestTodoAddsATask(t *testing.T) {
	book := &fakeBook{}
	reply := NewRunner("test", fakeML{}, book, nil).Run(context.Background(), "TODO  book the dentist ")
	if reply.Kind != Output || reply.Lines[0] != "added to your tasks: book the dentist" {
		t.Errorf("got %+v", reply)
	}
	if len(book.tasks) != 1 || book.tasks[0].Title != "book the dentist" {
		t.Errorf("tasks = %+v", book.tasks)
	}
}

func TestTodoListsOpenTasks(t *testing.T) {
	book := &fakeBook{tasks: []planner.Task{
		{Title: "done already", Done: true},
		{Title: "run", Due: "2026-12-08"},
		{Title: "read"},
	}}
	reply := NewRunner("test", fakeML{}, book, nil).Run(context.Background(), "todo")
	want := []string{"2 open task(s):", "· run (due 2026-12-08)", "· read"}
	if !slices.Equal(reply.Lines, want) {
		t.Errorf("got %q, want %q", reply.Lines, want)
	}
}

func TestTodoListIsCapped(t *testing.T) {
	book := &fakeBook{}
	for i := 0; i < 8; i++ {
		book.tasks = append(book.tasks, planner.Task{Title: fmt.Sprint("task ", i)})
	}
	reply := NewRunner("test", fakeML{}, book, nil).Run(context.Background(), "todo")
	if len(reply.Lines) != 1+maxListed+1 || !strings.Contains(reply.Lines[len(reply.Lines)-1], "3 more") {
		t.Errorf("got %q", reply.Lines)
	}
}

func TestTodoWithoutPlanner(t *testing.T) {
	reply := NewRunner("test", fakeML{}, nil, nil).Run(context.Background(), "todo x")
	if reply.Kind != Error {
		t.Errorf("got %+v, want an error reply", reply)
	}
}

// fakeSync reports a fixed status and counts syncs.
type fakeSync struct {
	status calsync.Status
	syncs  int
	fail   bool
}

func (f *fakeSync) Status() calsync.Status { return f.status }

func (f *fakeSync) Sync(context.Context) error {
	f.syncs++
	if f.fail {
		return errors.New("down")
	}
	now := time.Now()
	f.status.LastSync = &now
	return nil
}

func TestGoogleCommand(t *testing.T) {
	run := func(s Syncer, input string) Reply {
		return NewRunner("test", fakeML{}, nil, s).Run(context.Background(), input)
	}
	if r := run(nil, "google"); r.Kind != Error || !strings.Contains(r.Lines[0], "set up") {
		t.Errorf("without sync: %+v", r)
	}
	if r := run(&fakeSync{status: calsync.Status{Configured: true}}, "google"); !strings.Contains(r.Lines[0], "isn't connected") {
		t.Errorf("not connected: %+v", r)
	}
	connected := &fakeSync{status: calsync.Status{Configured: true, Connected: true}}
	if r := run(connected, "google sync"); r.Kind != Output || connected.syncs != 1 || !strings.Contains(r.Lines[0], "just now") {
		t.Errorf("sync: %+v (syncs %d)", r, connected.syncs)
	}
	failing := &fakeSync{status: calsync.Status{Configured: true, Connected: true}, fail: true}
	if r := run(failing, "google sync"); r.Kind != Error {
		t.Errorf("failed sync: %+v", r)
	}
}

func TestAgo(t *testing.T) {
	for d, want := range map[time.Duration]string{
		10 * time.Second: "just now", 3 * time.Minute: "3 min ago", 5 * time.Hour: "5 h ago", 50 * time.Hour: "2 days ago",
	} {
		if got := ago(d); got != want {
			t.Errorf("ago(%v) = %q, want %q", d, got, want)
		}
	}
}
