// planner.ts: the planner's rules for what to show where. Pure functions over the tasks
// and events the backend returns; the panels only display the results.

import type { PlannerEvent, Task } from "../api/client";

/**
 * Splits tasks into open and done, in the order to show them:
 *   open: dated tasks first, earliest (most urgent) due date first; then undated ones,
 *         oldest first, so nothing old gets buried.
 *   done: most recently created first.
 */
export function arrangeTasks(tasks: Task[]): { open: Task[]; done: Task[] } {
  const open = tasks.filter((t) => !t.done);
  const done = tasks.filter((t) => t.done);
  // sort's comparison returns <0 to put a first, >0 to put b first. localeCompare does
  // that for strings; ISO dates and timestamps compare correctly as text.
  open.sort((a, b) => {
    if (a.due && b.due) return a.due.localeCompare(b.due) || a.createdAt.localeCompare(b.createdAt);
    if (a.due) return -1; // only a has a date: a first
    if (b.due) return 1;
    return a.createdAt.localeCompare(b.createdAt);
  });
  done.sort((a, b) => b.createdAt.localeCompare(a.createdAt));
  return { open, done };
}

/** What's on one day: its events (all-day first, then by time) and the open tasks due. */
export function agendaFor(
  date: string,
  tasks: Task[],
  events: PlannerEvent[],
): { events: PlannerEvent[]; tasks: Task[] } {
  return {
    events: events
      .filter((e) => e.date === date)
      // `?? ""` treats a missing time as "" so all-day events sort before timed ones.
      .sort((a, b) => (a.time ?? "").localeCompare(b.time ?? "")),
    tasks: tasks.filter((t) => !t.done && t.due === date),
  };
}

/** The days that have something on them: events, or open tasks due. For calendar dots. */
export function busyDays(tasks: Task[], events: PlannerEvent[]): Set<string> {
  const days = new Set<string>(); // a *Set* holds each value at most once
  for (const e of events) days.add(e.date);
  for (const t of tasks) if (!t.done && t.due) days.add(t.due);
  return days;
}
