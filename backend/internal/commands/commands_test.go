package commands

import (
	"context"
	"errors"
	"fmt"
	"slices"
	"strings"
	"testing"

	"github.com/hospodskej/kaizen/backend/internal/planner"
)

// fakeML satisfies MLHealthChecker without any network: it just returns err.
type fakeML struct{ err error }

func (f fakeML) Health(context.Context) error { return f.err }

func TestHelpListsEveryCommand(t *testing.T) {
	r := NewRunner("test", fakeML{}, nil)
	reply := r.Run(context.Background(), "help")
	if reply.Kind != Output {
		t.Fatalf("kind = %q, want output", reply.Kind)
	}
	text := strings.Join(reply.Lines, "\n")
	for _, name := range []string{"help", "status", "todo"} {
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
			reply := NewRunner("1.2.3", fakeML{err: tc.mlErr}, nil).Run(context.Background(), "status")
			if reply.Kind != Output || !slices.Equal(reply.Lines, []string{tc.want}) {
				t.Errorf("got %+v, want output %q", reply, tc.want)
			}
		})
	}
}

func TestNamesIgnoreCaseAndSpaces(t *testing.T) {
	reply := NewRunner("test", fakeML{}, nil).Run(context.Background(), "  HeLp ")
	if reply.Kind != Output {
		t.Errorf("kind = %q, want output", reply.Kind)
	}
}

func TestUnknownCommand(t *testing.T) {
	reply := NewRunner("test", fakeML{}, nil).Run(context.Background(), " launch rockets ")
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
	reply := NewRunner("test", fakeML{}, book).Run(context.Background(), "TODO  book the dentist ")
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
	reply := NewRunner("test", fakeML{}, book).Run(context.Background(), "todo")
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
	reply := NewRunner("test", fakeML{}, book).Run(context.Background(), "todo")
	if len(reply.Lines) != 1+maxListed+1 || !strings.Contains(reply.Lines[len(reply.Lines)-1], "3 more") {
		t.Errorf("got %q", reply.Lines)
	}
}

func TestTodoWithoutPlanner(t *testing.T) {
	reply := NewRunner("test", fakeML{}, nil).Run(context.Background(), "todo x")
	if reply.Kind != Error {
		t.Errorf("got %+v, want an error reply", reply)
	}
}
