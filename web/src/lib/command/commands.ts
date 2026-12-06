// commands.ts: what each command typed into the command line does.
//
// Like the other logic modules, this has no Svelte or DOM code. Anything that reaches the
// outside world (the backend) comes in as a parameter ("dependency injection"), so tests
// can pass a fake backend and check the replies.

import { ApiError, type Health } from "../api/client";

/** What a command answers: lines of text to show, and how to show them. */
export interface Reply {
  lines: string[];
  /** "error" lines are shown in a warning colour. */
  kind: "output" | "error";
  /** true = wipe the shown output first (the `clear` command). */
  clear?: boolean;
}

/** Everything commands need from outside. */
export interface CommandDeps {
  getHealth: () => Promise<Health>;
}

interface Command {
  /** One line for `help`. */
  description: string;
  /** May return a Reply directly or a Promise of one (for commands that wait). */
  run: (deps: CommandDeps) => Reply | Promise<Reply>;
}

// A *Record* maps keys to values: here, command names to commands. Adding a command is
// adding an entry; `help` lists them automatically.
const COMMANDS: Record<string, Command> = {
  help: {
    description: "list the commands",
    run: () => ({ kind: "output", lines: helpLines() }),
  },
  status: {
    description: "check the backend and the services behind it",
    run: async ({ getHealth }) => {
      // try/catch: if anything inside `try` throws an error, `catch` handles it instead of
      // the error reaching the page.
      try {
        return { kind: "output", lines: [formatHealth(await getHealth())] };
      } catch (error) {
        return { kind: "error", lines: [describeError(error)] };
      }
    },
  },
  clear: {
    description: "clear this output",
    run: () => ({ kind: "output", lines: [], clear: true }),
  },
};

function helpLines(): string[] {
  // Object.entries turns { a: 1 } into [["a", 1]]; padEnd lines the descriptions up.
  return Object.entries(COMMANDS).map(([name, cmd]) => `${name.padEnd(8)}${cmd.description}`);
}

/** One line summarising the backend's health, e.g. "backend ok · version 0.1.0 · ml ok". */
export function formatHealth(health: Health): string {
  const parts = [`backend ${health.status}`, `version ${health.version}`];
  for (const [name, state] of Object.entries(health.dependencies)) parts.push(`${name} ${state}`);
  return parts.join(" · ");
}

function describeError(error: unknown): string {
  // `instanceof` checks what kind of error it is. ApiError = the backend answered with an
  // error status; anything else usually means it couldn't be reached at all.
  if (error instanceof ApiError) {
    return `backend answered HTTP ${error.status}. Is it running?`;
  }
  return "backend unreachable. Is it running?";
}

/**
 * Run one line typed by the user. Command names ignore case and surrounding spaces.
 * Always resolves to a Reply, even for unknown commands or failures, so the caller only
 * ever has to display it.
 */
export async function runCommand(input: string, deps: CommandDeps): Promise<Reply> {
  const name = input.trim().toLowerCase();
  if (name === "") return { kind: "output", lines: [] };
  // Object.hasOwn makes sure `name` is one of ours, not a built-in property such as
  // "toString" that every object has.
  const command = Object.hasOwn(COMMANDS, name) ? COMMANDS[name] : undefined;
  if (!command) {
    return { kind: "error", lines: [`unknown command "${input.trim()}". Type help.`] };
  }
  return command.run(deps);
}
