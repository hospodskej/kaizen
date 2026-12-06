// state.svelte.ts: the planner's live state, shared by its three panels.
//
// The `.svelte.ts` ending lets this plain TypeScript file use Svelte's runes: fields
// declared with $state are *reactive*, so every panel showing them updates by itself
// when they change. The panels stay simple: they display this state and call its methods.

import * as api from "../api/client";
import type { GoogleStatus, PlannerEvent, Task } from "../api/client";
import { parseISO, todayISO } from "./dates";

/** The backend calls the planner needs. Tests pass fakes; the app passes the real ones. */
export type PlannerApi = Pick<
  typeof api, // `typeof api` is the type of the whole client module...
  | "listTasks"
  | "createTask"
  | "updateTask"
  | "deleteTask"
  | "listEvents"
  | "createEvent"
  | "deleteEvent"
  | "getGoogleStatus"
  | "syncGoogle"
  | "disconnectGoogle"
>; // ...and Pick keeps just these functions from it.

export class PlannerState {
  tasks: Task[] = $state([]);
  events: PlannerEvent[] = $state([]);
  /** Today, and the day shown in the agenda (YYYY-MM-DD). */
  today = $state(todayISO());
  selected = $state(todayISO());
  /** The month the calendar shows. */
  month = $state(parseISO(todayISO()));
  /** The last problem talking to the backend, shown in the panels; null when fine. */
  error: string | null = $state(null);
  loaded = $state(false);
  /** Google Calendar's connection state; null until loaded. */
  google: GoogleStatus | null = $state(null);

  constructor(private readonly backend: PlannerApi = api) {}

  /** Fetch everything. Both requests run at the same time (Promise.all waits for both). */
  async load(): Promise<void> {
    await this.attempt(async () => {
      const [tasks, events, google] = await Promise.all([
        this.backend.listTasks(),
        this.backend.listEvents(),
        this.backend.getGoogleStatus(),
      ]);
      this.tasks = tasks;
      this.events = events;
      this.google = google;
      this.today = todayISO(); // the page may have stayed open past midnight
      this.loaded = true;
    });
  }

  async addTask(title: string, due?: string): Promise<boolean> {
    return this.attempt(async () => {
      // `...(due ? { due } : {})` adds the due field only when there is one.
      const task = await this.backend.createTask({ title, ...(due ? { due } : {}) });
      this.tasks = [...this.tasks, task];
    });
  }

  async toggleTask(task: Task): Promise<void> {
    await this.attempt(async () => {
      const updated = await this.backend.updateTask(task.id, { done: !task.done });
      this.tasks = this.tasks.map((t) => (t.id === updated.id ? updated : t));
    });
  }

  async deleteTask(task: Task): Promise<void> {
    await this.attempt(async () => {
      await this.backend.deleteTask(task.id);
      this.tasks = this.tasks.filter((t) => t.id !== task.id);
    });
  }

  /** Add an event on the selected day; `time` is "HH:MM" or empty for all day. */
  async addEvent(title: string, time?: string): Promise<boolean> {
    return this.attempt(async () => {
      const event = await this.backend.createEvent({ title, date: this.selected, ...(time ? { time } : {}) });
      this.events = [...this.events, event];
    });
  }

  async deleteEvent(event: PlannerEvent): Promise<void> {
    await this.attempt(async () => {
      await this.backend.deleteEvent(event.id);
      this.events = this.events.filter((e) => e.id !== event.id);
    });
  }

  /** Sync with Google Calendar now, then show the result. */
  async syncGoogle(): Promise<void> {
    await this.attempt(async () => {
      this.google = await this.backend.syncGoogle();
      this.events = await this.backend.listEvents();
    });
  }

  /** Disconnect Google Calendar: its events leave Kaizen (they stay in Google). */
  async disconnectGoogle(): Promise<void> {
    await this.attempt(async () => {
      await this.backend.disconnectGoogle();
      const [google, events] = await Promise.all([this.backend.getGoogleStatus(), this.backend.listEvents()]);
      this.google = google;
      this.events = events;
    });
  }

  /** Show a day in the agenda, and its month in the calendar. */
  select(date: string): void {
    this.selected = date;
    this.month = parseISO(date);
  }

  /** Flip the calendar a month forward (1) or back (-1). */
  shiftMonth(delta: number): void {
    const { year, month0 } = this.month;
    // Date.UTC rolls month 12 over into January of the next year, and -1 into December.
    const next = new Date(Date.UTC(year, month0 + delta, 1));
    this.month = { year: next.getUTCFullYear(), month0: next.getUTCMonth(), day: 1 };
  }

  /**
   * Run one backend action, recording any failure in `error` instead of letting it
   * escape. Returns whether it worked (forms keep their text when it didn't).
   */
  private async attempt(action: () => Promise<void>): Promise<boolean> {
    try {
      await action();
      this.error = null;
      return true;
    } catch (e) {
      this.error = e instanceof api.ApiError ? e.message : "can't reach the backend. Is it running?";
      return false;
    }
  }
}
