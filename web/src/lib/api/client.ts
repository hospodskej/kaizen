// client.ts: the one place the web app talks to the Go backend.
//
// Components never call fetch() themselves. They call functions from here, so URLs,
// error handling and types live in one place.
//
// The types come from schema.d.ts, which is *generated* from the contract in
// api/http/backend.yaml with `npm run gen:api`. When the contract changes, regenerate it,
// and TypeScript will point at every place in the app that needs updating.

import type { components } from "./schema";

// Shorter names for the generated types.
export type Health = components["schemas"]["Health"];
export type CommandReply = components["schemas"]["CommandReply"];
export type Task = components["schemas"]["Task"];
export type NewTask = components["schemas"]["NewTask"];
export type TaskUpdate = components["schemas"]["TaskUpdate"];
export type PlannerEvent = components["schemas"]["Event"]; // "Event" is taken by the DOM
export type NewEvent = components["schemas"]["NewEvent"];
export type GoogleStatus = components["schemas"]["GoogleStatus"];

// Thrown when the backend answers with an error status.
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

// All backend endpoints live under this prefix. It's a relative URL: in development Vite
// forwards it to the backend (see vite.config.ts); in production the backend serves the
// app itself, so the same URL works in both.
const BASE = "/api/v1";

/**
 * Send one request to the backend and return its JSON answer typed as T. `<T>` makes
 * this a *generic* function: the caller says which type it expects, e.g.
 * request<Health>("GET", "/health"). With a `body`, it's sent as JSON.
 *
 * On an error status it throws an ApiError, using the backend's own explanation (the
 * contract's Error schema: {"error": "..."}) as the message when there is one.
 * `async` functions return a Promise; `await` waits for it without blocking the page.
 */
async function request<T>(
  method: "GET" | "POST" | "PATCH" | "DELETE", // a union type: only these four strings
  path: string,
  body?: unknown, // `?`: optional; `unknown` = any value, but must be checked before use
  fetchImpl: typeof fetch = fetch,
): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetchImpl(`${BASE}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body), // object → JSON text
  });
  if (!response.ok) {
    // .catch(() => null): if the error body isn't JSON, carry on without it.
    const problem = (await response.json().catch(() => null)) as { error?: string } | null;
    throw new ApiError(response.status, problem?.error ?? `${method} ${path} failed with HTTP ${response.status}`);
  }
  // 204 No Content (a successful DELETE) has no body to read.
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Backend health, including whether it can reach its internal services. */
export function getHealth(fetchImpl?: typeof fetch): Promise<Health> {
  return request<Health>("GET", "/health", undefined, fetchImpl);
}

/** Run one line from the command line on the backend. */
export function sendCommand(input: string, fetchImpl?: typeof fetch): Promise<CommandReply> {
  return request<CommandReply>("POST", "/commands", { input }, fetchImpl);
}

// --- Planner (the /tasks and /events endpoints) -------------------------------------
// encodeURIComponent makes an id safe to put in a URL path, whatever it contains.

/** Every planner task. */
export async function listTasks(fetchImpl?: typeof fetch): Promise<Task[]> {
  const list = await request<{ tasks: Task[] }>("GET", "/tasks", undefined, fetchImpl);
  return list.tasks;
}

export function createTask(task: NewTask, fetchImpl?: typeof fetch): Promise<Task> {
  return request<Task>("POST", "/tasks", task, fetchImpl);
}

export function updateTask(id: string, changes: TaskUpdate, fetchImpl?: typeof fetch): Promise<Task> {
  return request<Task>("PATCH", `/tasks/${encodeURIComponent(id)}`, changes, fetchImpl);
}

export function deleteTask(id: string, fetchImpl?: typeof fetch): Promise<void> {
  return request<void>("DELETE", `/tasks/${encodeURIComponent(id)}`, undefined, fetchImpl);
}

/** Every calendar event, by date and time. */
export async function listEvents(fetchImpl?: typeof fetch): Promise<PlannerEvent[]> {
  const list = await request<{ events: PlannerEvent[] }>("GET", "/events", undefined, fetchImpl);
  return list.events;
}

export function createEvent(event: NewEvent, fetchImpl?: typeof fetch): Promise<PlannerEvent> {
  return request<PlannerEvent>("POST", "/events", event, fetchImpl);
}

export function deleteEvent(id: string, fetchImpl?: typeof fetch): Promise<void> {
  return request<void>("DELETE", `/events/${encodeURIComponent(id)}`, undefined, fetchImpl);
}

// --- Google Calendar (the /google endpoints) ----------------------------------------

/**
 * Where to send the browser to connect Google Calendar. It's a page navigation (a
 * link), not a fetch: the backend redirects on to Google's consent page.
 */
export const GOOGLE_CONNECT_URL = `${BASE}/google/connect`;

export function getGoogleStatus(fetchImpl?: typeof fetch): Promise<GoogleStatus> {
  return request<GoogleStatus>("GET", "/google", undefined, fetchImpl);
}

/** Sync now; answers with the status afterwards. */
export function syncGoogle(fetchImpl?: typeof fetch): Promise<GoogleStatus> {
  return request<GoogleStatus>("POST", "/google/sync", {}, fetchImpl);
}

export function disconnectGoogle(fetchImpl?: typeof fetch): Promise<void> {
  return request<void>("DELETE", "/google", undefined, fetchImpl);
}

