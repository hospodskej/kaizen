// pop.test.ts: unit tests for pop.ts, run with `npm test`.
import { describe, expect, it } from "vitest";
import { popStyle } from "./pop";

describe("popStyle", () => {
  it("starts on the node, tiny and invisible", () => {
    expect(popStyle(0, -300, 120)).toBe("transform: translate(-300.0px, 120.0px) scale(0.080); opacity: 0.000");
  });

  it("ends in place, full size", () => {
    expect(popStyle(1, -300, 120)).toBe("transform: translate(0.0px, 0.0px) scale(1.000); opacity: 1.000");
  });

  it("is halfway along at t = 0.5", () => {
    expect(popStyle(0.5, -300, 120)).toContain("translate(-150.0px, 60.0px)");
  });
});
