// history.test.ts: unit tests for history.ts, run with `npm test`.
import { describe, expect, it } from "vitest";
import { CommandHistory } from "./history";

describe("CommandHistory", () => {
  it("walks back through older commands and forward again", () => {
    const history = new CommandHistory();
    history.add("help");
    history.add("status");
    expect(history.previous("")).toBe("status");
    expect(history.previous("")).toBe("help");
    expect(history.previous("")).toBe("help"); // stops at the oldest
    expect(history.next()).toBe("status");
  });

  it("gives back what you were typing when you step past the newest", () => {
    const history = new CommandHistory();
    history.add("help");
    expect(history.previous("sta")).toBe("help");
    expect(history.next()).toBe("sta");
  });

  it("skips blank lines and immediate repeats", () => {
    const history = new CommandHistory();
    history.add("help");
    history.add("   ");
    history.add("help");
    expect(history.previous("")).toBe("help");
    expect(history.previous("")).toBe("help"); // only one entry
    expect(history.next()).toBe("");
  });

  it("keeps only the newest `limit` commands", () => {
    const history = new CommandHistory(2);
    history.add("one");
    history.add("two");
    history.add("three");
    expect(history.previous("")).toBe("three");
    expect(history.previous("")).toBe("two");
    expect(history.previous("")).toBe("two"); // "one" was dropped
  });

  it("does nothing on Down when not browsing", () => {
    const history = new CommandHistory();
    history.add("help");
    expect(history.next()).toBe("");
  });
});
