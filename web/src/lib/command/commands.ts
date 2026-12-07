// commands.ts: decides where each line typed into the command line is handled.
//
// Most commands run on the backend (POST /api/v1/commands, see api/http/backend.yaml):
// that's where the system's knowledge lives. Commands that are purely about this screen
// run here in the browser: `clear`, opening a segment and `home`/`exit`.
//
// Like the other logic modules, this has no Svelte or DOM code. The backend comes in as
// a parameter ("dependency injection"), so tests can pass a fake one and check replies.

import { ApiError, type CommandReply } from "../api/client";
import { SEGMENTS, isSegmentId, type Segment, type SegmentId } from "../segments/segments";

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
  /** The names that run it: the first is the main one, the rest are aliases. */
  names: string[];
  /** One line for `help`. */
  description: string;
  run: () => Reply;
}

// Commands handled in the browser, in the order `help` lists them. Every segment is one,
// generated from SEGMENTS; the `...` *spread* puts that list's items into this one.
const LOCAL: LocalCommand[] = [
  // (Object.values<Segment> states the values' type: TypeScript can't infer it from a
  // Record that has no keys yet.)
  ...Object.values<Segment>(SEGMENTS).map((segment) => ({
    names: [segment.id],
    description: segment.description,
    run: (): Reply => ({ kind: "output", lines: [segment.greeting], navigate: segment.id }),
  })),
  {
    names: ["home", "exit"],
    description: "close the panels, back to the main page",
    run: () => ({ kind: "output", lines: ["home."], navigate: "home" }),
  },
  {
    names: ["clear"],
    description: "clear this output",
    run: () => ({ kind: "output", lines: [], clear: true }),
  },
];

/** Finds a local command by any of its names. */
function findLocal(name: string): LocalCommand | undefined {
  return LOCAL.find((cmd) => cmd.names.includes(name));
}

/** One help line, in the same column layout as the backend's: "home, exit    close…". */
function helpLine(cmd: LocalCommand): string {
  return `${cmd.names.join(", ").padEnd(14)}${cmd.description}`;
}

/**
 * The full `help`: the backend lists its commands, the browser knows its own; this merges
 * them into one list, most useful first: segments, the backend's commands, home/exit,
 * clear, and `help` itself last.
 */
function mergeHelp(backendLines: string[]): string[] {
  const isHelpLine = (line: string) => line.startsWith("help ");
  const isSegment = (cmd: LocalCommand) => isSegmentId(cmd.names[0] ?? "");
  const segments = LOCAL.filter(isSegment);
  const others = LOCAL.filter((cmd) => !isSegment(cmd));
  return [
    ...segments.map(helpLine),
    ...backendLines.filter((line) => !isHelpLine(line)),
    ...others.map(helpLine),
    ...backendLines.filter(isHelpLine),
  ];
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
  // The command's name is the first word ("note buy milk" → "note").
  const name = (input.trim().split(/\s+/)[0] ?? "").toLowerCase();
  if (name === "") return { kind: "output", lines: [] };

  const local = findLocal(name);
  if (local) return local.run();

  // try/catch: if anything inside `try` throws, `catch` handles it instead of the error
  // reaching the page.
  try {
    const reply = await deps.sendCommand(input.trim());
    // The backend only knows its own commands; merge the browser's into its help.
    const lines = name === "help" ? mergeHelp(reply.lines) : reply.lines;
    return { kind: reply.kind, lines };
  } catch (error) {
    return { kind: "error", lines: [describeError(error)] };
  }
}
