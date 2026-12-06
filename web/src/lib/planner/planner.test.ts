// planner.test.ts: unit tests for dates.ts and planner.ts, run with `npm test`.
import { describe, expect, it } from "vitest";
import type { PlannerEvent, Task } from "../api/client";
import { addDays, dayHeading, describeDue, monthGrid, monthLabel, todayISO, toISO } from "./dates";
import { agendaFor, arrangeTasks, busyDays } from "./planner";

describe("dates", () => {
  it("formats today in the local time zone", () => {
    expect(todayISO(new Date(2026, 11, 6, 23, 59))).toBe("2026-12-06"); // late evening
  });

  it("rolls over months and years", () => {
    expect(toISO(2026, 12, 1)).toBe("2027-01-01");
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2026-03-01", -1)).toBe("2026-02-28");
  });

  it("builds a 6-week month starting on Monday", () => {
    const grid = monthGrid(2026, 11); // December 2026 starts on a Tuesday
    expect(grid).toHaveLength(6);
    expect(grid.every((week) => week.length === 7)).toBe(true);
    expect(grid[0]?.[0]).toBe("2026-11-30"); // the Monday before
    expect(grid[0]?.[1]).toBe("2026-12-01");
    expect(monthLabel(2026, 11)).toBe("December 2026");
  });

  it("describes due dates relative to today", () => {
    const today = "2026-12-06";
    expect(describeDue("2026-12-06", today)).toEqual({ text: "today", overdue: false });
    expect(describeDue("2026-12-07", today)).toEqual({ text: "tomorrow", overdue: false });
    expect(describeDue("2026-12-24", today)).toEqual({ text: "24 Dec", overdue: false });
    expect(describeDue("2026-12-01", today)).toEqual({ text: "overdue · 1 Dec", overdue: true });
  });

  it("heads days naturally", () => {
    expect(dayHeading("2026-12-06", "2026-12-06")).toBe("Today · Sun 6 Dec");
    expect(dayHeading("2026-12-07", "2026-12-06")).toBe("Tomorrow · Mon 7 Dec");
    expect(dayHeading("2026-12-24", "2026-12-06")).toBe("Thu 24 Dec");
  });
});

// Builds a task with sensible defaults; `...fields` overrides any of them.
function task(fields: Partial<Task>): Task {
  return { id: "x", title: "t", done: false, createdAt: "2026-12-01T00:00:00Z", ...fields };
}

describe("arrangeTasks", () => {
  it("puts dated tasks first by due date, then undated by age, done ones apart", () => {
    const { open, done } = arrangeTasks([
      task({ title: "undated new", createdAt: "2026-12-05T00:00:00Z" }),
      task({ title: "due later", due: "2026-12-20" }),
      task({ title: "finished", done: true }),
      task({ title: "undated old", createdAt: "2026-11-01T00:00:00Z" }),
      task({ title: "due soon", due: "2026-12-07" }),
    ]);
    expect(open.map((t) => t.title)).toEqual(["due soon", "due later", "undated old", "undated new"]);
    expect(done.map((t) => t.title)).toEqual(["finished"]);
  });
});

describe("agendaFor and busyDays", () => {
  const events: PlannerEvent[] = [
    { id: "1", title: "evening", date: "2026-12-08", time: "18:30" },
    { id: "2", title: "all day", date: "2026-12-08" },
    { id: "3", title: "other day", date: "2026-12-09" },
  ];
  const tasks = [
    task({ title: "due that day", due: "2026-12-08" }),
    task({ title: "done that day", due: "2026-12-08", done: true }),
    task({ title: "due later", due: "2026-12-10" }),
  ];

  it("lists a day's events (all-day first) and open tasks due", () => {
    const day = agendaFor("2026-12-08", tasks, events);
    expect(day.events.map((e) => e.title)).toEqual(["all day", "evening"]);
    expect(day.tasks.map((t) => t.title)).toEqual(["due that day"]);
  });

  it("marks days with events or open tasks", () => {
    expect([...busyDays(tasks, events)].sort()).toEqual(["2026-12-08", "2026-12-09", "2026-12-10"]);
  });
});
