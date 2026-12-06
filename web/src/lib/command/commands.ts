// commands.ts: decides where each line typed into the command line is handled.
//
// Most commands run on the backend (POST /api/v1/commands, see api/http/backend.yaml):
// that's where the system's knowledge lives. Commands that are purely about this screen
// run here in the browser: `clear`, opening a segment (e.g. `plans`) and `home`.
//
// Like the other logic modules, this has no Svelte or DOM code. The backend comes in as
// a parameter ("dependency injection"), so tests can pass a fake one and check replies.

import { ApiError, type CommandReply } from "../api/client";
import { SEGMENTS, type SegmentId } from "../segments/segments";

/** What to show for a command: lines of text, and how to show them. */
export interface Reply {
  lines: string[];
  /** "error" lines are shown in a warning colour. */
  kind: "output" | "error";
  /** true = wipe the shown output first (the `clear` command). */
  clear?: boolean;
  /** Open a segment, or "home" to close it (the page does the actual navigating). */
  navigate?: SegmentId | "home";
}

/** Everything commands need from outside. */
export interface CommandDeps {
  sendCommand: (input: string) => Promise<CommandReply>;
}

interface LocalCommand {
  /** One line for `help`. */
  description: string;
  run: () => Reply;
}

// Commands handled in the browser. A *Record* maps keys to values: names to commands.
// Every segment is one, generated from SEGMENTS (Object.fromEntries turns [key, value]
// pairs into an object; the `...` *spread* copies its entries into this one).
const LOCAL: Record<string, LocalCommand> = {
  ...Object.fromEntries(
    Object.values(SEGMENTS).map((segment) => [
      segment.id,
      {
        description: segment.description,
        run: (): Reply => ({ kind: "output", lines: [segment.greeting], navigate: segment.id }),
      },
    ]),
  ),
  home: {
    description: "close the panels, back to the network",
    run: () => ({ kind: "output", lines: ["home."], navigate: "home" }),
  },
  clear: {
    description: "clear this output",
    run: () => ({ kind: "output", lines: [], clear: true }),
  },
};

/** The `help` lines for the local commands, in the same column layout as the backend's. */
function localHelp(): string[] {
  // Object.entries turns { a: 1 } into [["a", 1]]; padEnd lines the descriptions up.
  return Object.entries(LOCAL).map(([name, cmd]) => `${name.padEnd(14)}${cmd.description}`);
}

function describeError(error: unknown): string {
  // `instanceof` checks what kind of error it is. ApiError = the backend answered with an
  // error status (its message says why); anything else means it couldn't be reached.
  if (error instanceof ApiError) return `backend error (HTTP ${error.status}): ${error.message}`;
  return "backend unreachable. Is it running?";
}

/**
 * Run one line typed by the user. Command names ignore case and surrounding spaces.
 * Always resolves to a Reply, even when the backend fails, so the caller only displays.
 */
export async function runCommand(input: string, deps: CommandDeps): Promise<Reply> {
  // The command's name is the first word ("todo buy milk" → "todo").
  const name = (input.trim().split(/\s+/)[0] ?? "").toLowerCase();
  if (name === "") return { kind: "output", lines: [] };

  // Object.hasOwn makes sure `name` is one of ours, not a built-in property such as
  // "toString" that every object has.
  const local = Object.hasOwn(LOCAL, name) ? LOCAL[name] : undefined;
  if (local) return local.run();

  // try/catch: if anything inside `try` throws, `catch` handles it instead of the error
  // reaching the page.
  try {
    const reply = await deps.sendCommand(input.trim());
    // The backend only knows its own commands; add the browser's to its help.
    const lines = name === "help" ? [...reply.lines, ...localHelp()] : reply.lines;
    return { kind: reply.kind, lines };
  } catch (error) {
    return { kind: "error", lines: [describeError(error)] };
  }
}
