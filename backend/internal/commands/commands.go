// Package commands runs the lines typed into the web app's command line.
//
// This package is pure logic: it knows nothing about HTTP. The httpapi package decodes
// the request and calls Runner.Run; that separation means this code is easy to test and
// could later be reused (say, by a chat bot or a voice assistant) without changes.
package commands

import (
	"context"
	"errors"
	"fmt"
	"strings"
	"time"

	"github.com/hospodskej/kaizen/backend/internal/calsync"
	"github.com/hospodskej/kaizen/backend/internal/planner"
)

// Kind says how the web app should show a reply.
//
// `type Kind string` declares a *named type* based on string. It behaves like a string,
// but the compiler won't let an arbitrary string be passed where a Kind is expected, which
// documents intent and catches mistakes.
type Kind string

// The two kinds, as a const block. These values appear in JSON, so they must match the
// CommandReply.kind enum in api/http/backend.yaml.
const (
	Output Kind = "output"
	Error  Kind = "error"
)

// Reply mirrors the CommandReply schema in api/http/backend.yaml. The `json:"..."` *struct
// tags* tell encoding/json which field name to use in JSON.
type Reply struct {
	Kind  Kind     `json:"kind"`
	Lines []string `json:"lines"`
}

// MLHealthChecker is what the status command needs from the ML service: a small
// interface, declared where it's used. mlclient.Client satisfies it; tests pass a fake.
type MLHealthChecker interface {
	Health(ctx context.Context) error
}

// TaskBook is what the todo command needs from the planner. planner.Store satisfies it;
// tests pass a fake.
type TaskBook interface {
	Tasks() []planner.Task
	AddTask(planner.NewTask) (planner.Task, error)
}

// Syncer is what the google command needs from the Google Calendar sync
// (calsync.Service has it).
type Syncer interface {
	Status() calsync.Status
	Sync(ctx context.Context) error
}

// command is one entry in the registry: what `help` says about it, and what it does.
// Lowercase = unexported: only this package can see it.
type command struct {
	usage       string // how to call it, for help: "todo [task]"
	description string
	// run is a *function-typed field*: it holds a function, called like c.run(ctx, args).
	// args is whatever was typed after the command's name, trimmed ("" if nothing).
	run func(ctx context.Context, args string) Reply
}

// Runner holds the registered commands and what they need to do their work.
type Runner struct {
	version  string
	ml       MLHealthChecker
	tasks    TaskBook           // nil when there's no planner (some tests)
	sync     Syncer             // nil when there's no calendar sync
	commands map[string]command // a *map*: name → command, for quick lookup
	names    []string           // registration order, so `help` lists them predictably
}

// NewRunner creates a Runner with every command registered. It returns a *pointer*
// (*Runner): one shared Runner instead of copies of it.
func NewRunner(version string, ml MLHealthChecker, tasks TaskBook, sync Syncer) *Runner {
	r := &Runner{version: version, ml: ml, tasks: tasks, sync: sync, commands: map[string]command{}}
	// r.help is a *method value*: the method bound to this particular r, usable like
	// any other function.
	r.add("help", "help", "list the commands", r.help)
	r.add("status", "status", "check the backend and the services behind it", r.status)
	r.add("todo", "todo [task]", "add a task to the planner, or list open tasks", r.todo)
	r.add("google", "google [sync]", "Google Calendar's status, or sync it now", r.google)
	return r
}

// add registers a command. A method has a *receiver* (r *Runner) before its name: that
// is the value it's called on, like `this` or `self` in other languages.
func (r *Runner) add(name, usage, description string, run func(context.Context, string) Reply) {
	r.commands[name] = command{usage: usage, description: description, run: run}
	r.names = append(r.names, name) // append returns the (possibly new) slice
}

// Run executes one line of input: the first word picks the command (ignoring case), the
// rest is its argument. It always returns a Reply, even for unknown commands, so the
// caller just sends it on.
func (r *Runner) Run(ctx context.Context, input string) Reply {
	trimmed := strings.TrimSpace(input)
	// strings.Cut splits at the first space: "todo buy milk" → "todo", "buy milk", true.
	name, args, _ := strings.Cut(trimmed, " ")
	// The "comma ok" idiom: looking up a map key gives the value and whether it existed.
	cmd, ok := r.commands[strings.ToLower(name)]
	if !ok {
		// %q prints the value in double quotes, escaping anything unprintable.
		return Reply{Kind: Error, Lines: []string{fmt.Sprintf("unknown command %q. Type help.", trimmed)}}
	}
	return cmd.run(ctx, strings.TrimSpace(args))
}

// help lists every command with its description, usages padded into a column.
func (r *Runner) help(context.Context, string) Reply {
	// make([]string, 0, n) creates an empty slice with room for n items, so append
	// doesn't have to grow it step by step.
	lines := make([]string, 0, len(r.names))
	for _, name := range r.names { // range over a slice gives (index, value); _ skips index
		// %-14s pads the usage with spaces to 14 characters, left-aligned.
		lines = append(lines, fmt.Sprintf("%-14s%s", r.commands[name].usage, r.commands[name].description))
	}
	return Reply{Kind: Output, Lines: lines}
}

// status reports the backend's version and whether the ML service answers, in one line
// such as "backend ok · version 0.1.0 · ml ok".
func (r *Runner) status(ctx context.Context, _ string) Reply {
	// Give the ML service 2 seconds at most, so a hung service can't hang the command.
	ctx, cancel := context.WithTimeout(ctx, 2*time.Second)
	defer cancel() // `defer` runs when the function returns: always release the timer

	overall, ml := "ok", "ok" // two variables declared and assigned at once
	if err := r.ml.Health(ctx); err != nil {
		overall, ml = "degraded", "unreachable"
	}
	line := fmt.Sprintf("backend %s · version %s · ml %s", overall, r.version, ml)
	return Reply{Kind: Output, Lines: []string{line}}
}

// todo adds its argument as a planner task ("todo book the dentist"), or with no
// argument lists the open tasks.
func (r *Runner) todo(_ context.Context, args string) Reply {
	if r.tasks == nil {
		return Reply{Kind: Error, Lines: []string{"the planner isn't available"}}
	}
	if args == "" {
		return r.openTasks()
	}
	task, err := r.tasks.AddTask(planner.NewTask{Title: args})
	if err != nil {
		// Bad input and a full planner are the user's to fix: say why. Anything else
		// (a disk error) stays vague here; the HTTP layer logs such errors in full.
		if errors.Is(err, planner.ErrInvalid) || errors.Is(err, planner.ErrLimit) {
			return Reply{Kind: Error, Lines: []string{err.Error()}}
		}
		return Reply{Kind: Error, Lines: []string{"could not save the task"}}
	}
	return Reply{Kind: Output, Lines: []string{"added to your tasks: " + task.Title}}
}

// maxListed caps how many tasks `todo` prints, to keep the command line's output short.
const maxListed = 5

// openTasks lists up to maxListed open tasks, oldest first.
func (r *Runner) openTasks() Reply {
	var open []planner.Task // declared without a value: a nil slice, which append handles
	for _, t := range r.tasks.Tasks() {
		if !t.Done {
			open = append(open, t)
		}
	}
	if len(open) == 0 {
		return Reply{Kind: Output, Lines: []string{"no open tasks. Add one: todo <task>"}}
	}
	lines := []string{fmt.Sprintf("%d open task(s):", len(open))}
	for i, t := range open {
		if i == maxListed {
			lines = append(lines, fmt.Sprintf("…and %d more. Type plans to see them all.", len(open)-maxListed))
			break // leave the loop early
		}
		line := "· " + t.Title
		if t.Due != "" {
			line += " (due " + t.Due + ")"
		}
		lines = append(lines, line)
	}
	return Reply{Kind: Output, Lines: lines}
}

// google reports the Google Calendar connection, or with "sync" syncs it right away.
func (r *Runner) google(ctx context.Context, args string) Reply {
	if r.sync == nil || !r.sync.Status().Configured {
		return Reply{Kind: Error, Lines: []string{"Google Calendar isn't set up yet: see docs/google-calendar.md"}}
	}
	if !r.sync.Status().Connected {
		return Reply{Kind: Output, Lines: []string{"Google Calendar isn't connected. Type plans, then Connect in the calendar."}}
	}
	switch strings.ToLower(args) {
	case "":
	case "sync":
		if err := r.sync.Sync(ctx); err != nil {
			return Reply{Kind: Error, Lines: []string{"sync failed: Google Calendar couldn't be reached. Try again later."}}
		}
	default:
		return Reply{Kind: Error, Lines: []string{`try "google" or "google sync"`}}
	}

	st := r.sync.Status()
	line := "Google Calendar connected"
	if st.LastSync != nil {
		line += " · synced " + ago(time.Since(*st.LastSync))
	}
	if st.Error != "" {
		return Reply{Kind: Error, Lines: []string{line, "problem: " + st.Error}}
	}
	return Reply{Kind: Output, Lines: []string{line}}
}

// ago describes a duration the way people say it: "just now", "3 min ago", "2 h ago".
func ago(d time.Duration) string {
	switch {
	case d < time.Minute:
		return "just now"
	case d < time.Hour:
		return fmt.Sprintf("%d min ago", int(d.Minutes()))
	case d < 24*time.Hour:
		return fmt.Sprintf("%d h ago", int(d.Hours()))
	default:
		return fmt.Sprintf("%d days ago", int(d.Hours()/24))
	}
}
