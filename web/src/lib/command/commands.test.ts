// commands.test.ts: unit tests for commands.ts, run with `npm test`.
import { describe, expect, it } from "vitest";
import { ApiError, type Health } from "../api/client";
import { type CommandDeps, formatHealth, runCommand } from "./commands";

const healthy: Health = {
  status: "ok",
  service: "backend",
  version: "0.1.0",
  dependencies: { ml: "ok" },
};

/** A fake backend that answers `health`, or fails with `error`. */
function deps(health: Health | Error): CommandDeps {
  return {
    getHealth: () => (health instanceof Error ? Promise.reject(health) : Promise.resolve(health)),
  };
}

describe("runCommand", () => {
  it("lists every command for help", async () => {
    const reply = await runCommand("help", deps(healthy));
    expect(reply.kind).toBe("output");
    const text = reply.lines.join("\n");
    for (const name of ["help", "status", "clear"]) expect(text).toContain(name);
  });

  it("ignores case and surrounding spaces", async () => {
    expect((await runCommand("  HELP ", deps(healthy))).kind).toBe("output");
  });

  it("reports the backend's health for status", async () => {
    const reply = await runCommand("status", deps(healthy));
    expect(reply).toEqual({ kind: "output", lines: ["backend ok · version 0.1.0 · ml ok"] });
  });

  it("explains when the backend can't be reached", async () => {
    const down = await runCommand("status", deps(new TypeError("fetch failed")));
    expect(down.kind).toBe("error");
    expect(down.lines[0]).toContain("unreachable");

    const failing = await runCommand("status", deps(new ApiError(502, "bad gateway")));
    expect(failing.kind).toBe("error");
    expect(failing.lines[0]).toContain("502");
  });

  it("asks to clear the output for clear", async () => {
    expect((await runCommand("clear", deps(healthy))).clear).toBe(true);
  });

  it("rejects unknown commands, including built-in object properties", async () => {
    for (const input of ["launch", "toString", "constructor"]) {
      const reply = await runCommand(input, deps(healthy));
      expect(reply.kind).toBe("error");
      expect(reply.lines[0]).toContain(`"${input}"`);
    }
  });

  it("answers nothing for an empty line", async () => {
    expect((await runCommand("   ", deps(healthy))).lines).toEqual([]);
  });
});

describe("formatHealth", () => {
  it("lists degraded dependencies", () => {
    const degraded: Health = { ...healthy, status: "degraded", dependencies: { ml: "unreachable" } };
    expect(formatHealth(degraded)).toBe("backend degraded · version 0.1.0 · ml unreachable");
  });
});
