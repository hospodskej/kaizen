// state.test.ts: tests for the planner's shared state, with a fake backend.
import { describe, expect, it } from "vitest";
import { ApiError, type GoogleStatus, type PlannerEvent, type Task } from "../api/client";
import { PlannerState, type PlannerApi } from "./state.svelte";

/** A fake backend that keeps tasks and events in memory, like the real one would. */
function fakeBackend(): PlannerApi {
  let tasks: Task[] = [];
  let events: PlannerEvent[] = [];
  let google: GoogleStatus = { configured: true, connected: true };
  let next = 0;
  const id = () => String(next++).padStart(16, "0");
  return {
    listTasks: async () => tasks,
    createTask: async (t) => {
      if (!t.title.trim()) throw new ApiError(400, "invalid: title must not be blank");
      const task = { id: id(), title: t.title, done: false, createdAt: "", ...(t.due ? { due: t.due } : {}) };
      tasks = [...tasks, task];
      return task;
    },
    updateTask: async (taskId, changes) => {
      tasks = tasks.map((t) => (t.id === taskId ? { ...t, ...changes } : t));
      return tasks.find((t) => t.id === taskId)!;
    },
    deleteTask: async (taskId) => {
      tasks = tasks.filter((t) => t.id !== taskId);
    },
    listEvents: async () => events,
    createEvent: async (e) => {
      const event = { id: id(), ...e };
      events = [...events, event];
      return event;
    },
    deleteEvent: async (eventId) => {
      events = events.filter((e) => e.id !== eventId);
    },
    getGoogleStatus: async () => google,
    syncGoogle: async () => {
      // Pretend Google had one event to bring in.
      events = [...events, { id: id(), title: "From Google", date: "2026-12-24", googleId: "g1", fromGoogle: true }];
      google = { ...google, lastSync: "2026-12-06T12:00:00Z" };
      return google;
    },
    disconnectGoogle: async () => {
      events = events.filter((e) => !e.fromGoogle);
      google = { configured: true, connected: false };
    },
  };
}

describe("PlannerState", () => {
  it("adds, ticks off and deletes tasks", async () => {
    const state = new PlannerState(fakeBackend());
    expect(await state.addTask("Run", "2026-12-08")).toBe(true);
    expect(state.tasks.map((t) => [t.title, t.due])).toEqual([["Run", "2026-12-08"]]);

    await state.toggleTask(state.tasks[0]!);
    expect(state.tasks[0]?.done).toBe(true);

    await state.deleteTask(state.tasks[0]!);
    expect(state.tasks).toEqual([]);
  });

  it("adds events on the selected day", async () => {
    const state = new PlannerState(fakeBackend());
    state.select("2026-12-24");
    await state.addEvent("Dinner", "19:00");
    expect(state.events[0]).toMatchObject({ title: "Dinner", date: "2026-12-24", time: "19:00" });
    expect(state.month).toMatchObject({ year: 2026, month0: 11 }); // the calendar follows
  });

  it("reports backend errors instead of throwing", async () => {
    const state = new PlannerState(fakeBackend());
    expect(await state.addTask("   ")).toBe(false);
    expect(state.error).toBe("invalid: title must not be blank");
    await state.addTask("ok");
    expect(state.error).toBeNull(); // cleared by the next success
  });

  it("explains when the backend is unreachable", async () => {
    const state = new PlannerState({
      ...fakeBackend(),
      listTasks: async () => {
        throw new TypeError("fetch failed");
      },
    });
    await state.load();
    expect(state.loaded).toBe(false);
    expect(state.error).toContain("can't reach the backend");
  });

  it("flips months across years", () => {
    const state = new PlannerState(fakeBackend());
    state.select("2026-12-15");
    state.shiftMonth(1);
    expect(state.month).toMatchObject({ year: 2027, month0: 0 });
    state.shiftMonth(-2);
    expect(state.month).toMatchObject({ year: 2026, month0: 10 });
  });

  it("syncs and disconnects Google Calendar", async () => {
    const state = new PlannerState(fakeBackend());
    await state.load();
    expect(state.google?.connected).toBe(true);

    await state.syncGoogle();
    expect(state.events.map((e) => e.title)).toEqual(["From Google"]);
    expect(state.google?.lastSync).toBeTruthy();

    await state.disconnectGoogle();
    expect(state.google?.connected).toBe(false);
    expect(state.events).toEqual([]); // Google's events leave with it
  });
});
