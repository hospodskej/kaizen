// google.test.ts: tests for google.ts and the `ago` date helper.
import { describe, expect, it } from "vitest";
import { ago } from "./dates";
import { googleReturn } from "./google";

describe("googleReturn", () => {
  it("opens the planner after connecting", () => {
    expect(googleReturn("?google=connected")).toMatchObject({ kind: "output", openPlanner: true });
  });

  it("explains failures without opening anything", () => {
    for (const outcome of ["denied", "failed", "not-set-up"]) {
      expect(googleReturn(`?google=${outcome}`)).toMatchObject({ kind: "error", openPlanner: false });
    }
  });

  it("ignores anything else", () => {
    expect(googleReturn("")).toBeNull();
    expect(googleReturn("?google=<script>")).toBeNull();
    expect(googleReturn("?other=connected")).toBeNull();
  });
});

describe("ago", () => {
  const now = new Date("2026-12-06T12:00:00Z");
  it("says how long ago, roughly", () => {
    expect(ago("2026-12-06T11:59:30Z", now)).toBe("just now");
    expect(ago("2026-12-06T11:57:00Z", now)).toBe("3 min ago");
    expect(ago("2026-12-06T09:00:00Z", now)).toBe("3 h ago");
    expect(ago("2026-12-04T12:00:00Z", now)).toBe("2 days ago");
  });
});
