// expiry.test.ts: unit tests for expiry.ts, run with `npm test`.
import { describe, expect, it } from "vitest";
import { OUTPUT_LIFETIME_MS, unexpired } from "./expiry";

describe("unexpired", () => {
  const lines = [
    { text: "old", shownAt: 0 },
    { text: "new", shownAt: 20_000 },
  ];

  it("keeps lines younger than the lifetime", () => {
    expect(unexpired(lines, 29_999).map((l) => l.text)).toEqual(["old", "new"]);
  });

  it("drops lines once they reach the lifetime", () => {
    expect(unexpired(lines, 30_000).map((l) => l.text)).toEqual(["new"]);
    expect(unexpired(lines, 50_000)).toEqual([]);
  });

  it("returns the same array when nothing expired, so callers can skip work", () => {
    expect(unexpired(lines, 1_000)).toBe(lines);
  });

  it("accepts a different lifetime", () => {
    expect(unexpired(lines, 25_000, 10_000).map((l) => l.text)).toEqual(["new"]);
  });

  it("defaults to 30 seconds", () => {
    expect(OUTPUT_LIFETIME_MS).toBe(30_000);
  });
});
