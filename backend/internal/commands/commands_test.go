package commands

import (
	"context"
	"errors"
	"slices"
	"strings"
	"testing"
)

// fakeML satisfies MLHealthChecker without any network: it just returns err.
type fakeML struct{ err error }

func (f fakeML) Health(context.Context) error { return f.err }

func TestHelpListsEveryCommand(t *testing.T) {
	r := NewRunner("test", fakeML{})
	reply := r.Run(context.Background(), "help")
	if reply.Kind != Output {
		t.Fatalf("kind = %q, want output", reply.Kind)
	}
	text := strings.Join(reply.Lines, "\n")
	for _, name := range []string{"help", "status"} {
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
			reply := NewRunner("1.2.3", fakeML{err: tc.mlErr}).Run(context.Background(), "status")
			if reply.Kind != Output || !slices.Equal(reply.Lines, []string{tc.want}) {
				t.Errorf("got %+v, want output %q", reply, tc.want)
			}
		})
	}
}

func TestNamesIgnoreCaseAndSpaces(t *testing.T) {
	reply := NewRunner("test", fakeML{}).Run(context.Background(), "  HeLp ")
	if reply.Kind != Output {
		t.Errorf("kind = %q, want output", reply.Kind)
	}
}

func TestUnknownCommand(t *testing.T) {
	reply := NewRunner("test", fakeML{}).Run(context.Background(), " launch rockets ")
	want := []string{`unknown command "launch rockets". Type help.`}
	if reply.Kind != Error || !slices.Equal(reply.Lines, want) {
		t.Errorf("got %+v, want error %q", reply, want)
	}
}
