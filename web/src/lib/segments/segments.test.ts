// segments.test.ts: unit tests for segments.ts, run with `npm test`.
import { describe, expect, it } from "vitest";
import { createNetwork, nodeToward } from "../network/network";
import { SEGMENTS, isSegmentId, type Segment } from "./segments";

describe("segments", () => {
  it("recognises segment ids, and nothing else", () => {
    expect(isSegmentId("toString")).toBe(false); // a property every object has
    expect(isSegmentId("home")).toBe(false); // a command, but not a segment
  });

  it("gives each segment its own node", () => {
    const network = createNetwork({ nodeCount: 170, linksPerNode: 4, seed: 20261205 });
    const nodes = Object.values<Segment>(SEGMENTS).map((s) => nodeToward(network, s.direction));
    expect(new Set(nodes).size).toBe(nodes.length);
  });
});
