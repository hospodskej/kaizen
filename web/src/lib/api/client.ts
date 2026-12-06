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
 * GET a JSON endpoint and return it typed as T. `<T>` makes this a *generic* function:
 * the caller says which type it expects, e.g. getJson<Health>("/health").
 * `async` functions return a Promise; `await` waits for it without blocking the page.
 */
async function getJson<T>(path: string, fetchImpl: typeof fetch = fetch): Promise<T> {
  const response = await fetchImpl(`${BASE}${path}`, { headers: { Accept: "application/json" } });
  if (!response.ok) {
    throw new ApiError(response.status, `GET ${path} failed with HTTP ${response.status}`);
  }
  return (await response.json()) as T;
}

/**
 * POST `body` as JSON and return the JSON answer typed as T. On an error status, the
 * backend's own explanation (the contract's Error schema: {"error": "..."}) becomes the
 * ApiError's message when there is one.
 */
async function postJson<T>(path: string, body: unknown, fetchImpl: typeof fetch = fetch): Promise<T> {
  const response = await fetchImpl(`${BASE}${path}`, {
    method: "POST",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify(body), // turns a JavaScript object into JSON text
  });
  if (!response.ok) {
    // .catch(() => null): if the error body isn't JSON, carry on without it.
    const problem = (await response.json().catch(() => null)) as { error?: string } | null;
    throw new ApiError(response.status, problem?.error ?? `POST ${path} failed with HTTP ${response.status}`);
  }
  return (await response.json()) as T;
}

/** Backend health, including whether it can reach its internal services. */
export function getHealth(fetchImpl?: typeof fetch): Promise<Health> {
  return getJson<Health>("/health", fetchImpl);
}

/** Run one line from the command line on the backend. */
export function sendCommand(input: string, fetchImpl?: typeof fetch): Promise<CommandReply> {
  return postJson<CommandReply>("/commands", { input }, fetchImpl);
}
