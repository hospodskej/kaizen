// google.ts: what to tell you when the browser comes back from connecting Google Calendar.
//
// The backend sends the browser back to the app with ?google=… in the address (see
// /google/callback in api/http/backend.yaml). The page reads it once, says what
// happened on the command line, and removes it from the address.

export interface GoogleReturn {
  kind: "output" | "error";
  text: string;
  /** Open the planner, so you see the calendar filling in. */
  openPlanner: boolean;
}

/** Reads `?google=…` from the page's query string; null when it isn't there. */
export function googleReturn(search: string): GoogleReturn | null {
  // URLSearchParams parses "?a=1&b=2" into something you can ask .get("a") of.
  switch (new URLSearchParams(search).get("google")) {
    case "connected":
      return { kind: "output", text: "Google Calendar connected. Your events are syncing.", openPlanner: true };
    case "denied":
      return { kind: "error", text: "Google Calendar wasn't connected: access was declined.", openPlanner: false };
    case "failed":
      return { kind: "error", text: "Connecting Google Calendar failed. Try again: plans → Connect.", openPlanner: false };
    case "not-set-up":
      return { kind: "error", text: "Google Calendar isn't set up yet: see docs/google-calendar.md.", openPlanner: false };
    default:
      return null;
  }
}
