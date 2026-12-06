// commands.test.ts: unit tests for commands.ts, run with `npm test`.
import { describe, expect, it } from "vitest";
import { ApiError, type CommandReply } from "../api/client";
import { type CommandDeps, runCommand } from "./commands";

/**
 * A fake backend: records what was sent and answers with `reply`, or fails with `error`.
 * `sent` is filled in as commands arrive, so tests can check what reached the backend.
 */
function fakeBackend(answer: CommandReply | Error): CommandDeps & { sent: string[] } {
  const sent: string[] = [];
  return {
    sent,
    sendCommand: (input) => {
      sent.push(input);
      return answer instanceof Error ? Promise.reject(answer) : Promise.resolve(answer);
    },
  };
}

describe("runCommand", () => {
  it("sends commands to the backend and shows its reply", async () => {
    const backend = fakeBackend({ kind: "output", lines: ["backend ok · version 0.1.0 · ml ok"] });
    const reply = await runCommand("  status ", backend);
    expect(backend.sent).toEqual(["status"]); // trimmed before sending
    expect(reply).toEqual({ kind: "output", lines: ["backend ok · version 0.1.0 · ml ok"] });
  });

  it("passes the backend's errors through, e.g. unknown commands", async () => {
    const backend = fakeBackend({ kind: "error", lines: ['unknown command "fly". Type help.'] });
    expect((await runCommand("fly", backend)).kind).toBe("error");
  });

  it("adds the browser's own commands to the backend's help", async () => {
    const backend = fakeBackend({ kind: "output", lines: ["help    list the commands"] });
    const reply = await runCommand("HELP", backend);
    expect(reply.lines.at(-1)).toBe("help    list the commands"); // help itself goes last
    expect(reply.lines.join("\n")).toContain("clear");
  });

  it("handles clear in the browser, without the backend", async () => {
    const backend = fakeBackend({ kind: "output", lines: [] });
    expect((await runCommand("clear", backend)).clear).toBe(true);
    expect(backend.sent).toEqual([]);
  });

  it("explains when the backend can't be reached", async () => {
    const reply = await runCommand("status", fakeBackend(new TypeError("fetch failed")));
    expect(reply.kind).toBe("error");
    expect(reply.lines[0]).toContain("unreachable");
  });

  it("shows the backend's reason for an error status", async () => {
    const reply = await runCommand("status", fakeBackend(new ApiError(400, "input must not be blank")));
    expect(reply).toEqual({
      kind: "error",
      lines: ["backend error (HTTP 400): input must not be blank"],
    });
  });

  it("doesn't treat built-in object properties as local commands", async () => {
    const backend = fakeBackend({ kind: "error", lines: ["unknown"] });
    await runCommand("toString", backend);
    expect(backend.sent).toEqual(["toString"]); // went to the backend, not run locally
  });

  it("answers nothing for an empty line, without calling the backend", async () => {
    const backend = fakeBackend({ kind: "output", lines: [] });
    expect((await runCommand("   ", backend)).lines).toEqual([]);
    expect(backend.sent).toEqual([]);
  });

  it("opens a segment, and goes home, in the browser", async () => {
    const backend = fakeBackend({ kind: "output", lines: [] });
    const plans = await runCommand(" Plans ", backend);
    expect(plans.navigate).toBe("plans");
    expect(plans.lines[0]).toContain("home"); // tells you how to close it
    expect((await runCommand("home", backend)).navigate).toBe("home");
    expect(backend.sent).toEqual([]); // neither reached the backend
  });

  it("sends commands with arguments to the backend whole", async () => {
    const backend = fakeBackend({ kind: "output", lines: ["added to your tasks: buy milk"] });
    await runCommand("todo buy milk", backend);
    expect(backend.sent).toEqual(["todo buy milk"]);
  });

  it("merges help into one list: segments first, help itself last", async () => {
    const backend = fakeBackend({
      kind: "output",
      lines: ["help          list the commands", "status        check the backend", "todo [task]   add a task"],
    });
    const names = (await runCommand("help", backend)).lines.map((line) => line.slice(0, 14).trim());
    expect(names).toEqual(["plans", "status", "todo [task]", "home, exit", "clear", "help"]);
  });

  it("treats exit like home", async () => {
    const backend = fakeBackend({ kind: "output", lines: [] });
    expect((await runCommand("EXIT", backend)).navigate).toBe("home");
    expect(backend.sent).toEqual([]);
  });
});

