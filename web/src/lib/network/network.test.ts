// network.test.ts: unit tests for network.ts, run with `npm test`.
//
// describe() groups related tests; it() is one test; expect(x).toBe(y) checks a value.
// Tests check *behaviour* (what the code promises), not how it's implemented.
import { describe, expect, it } from "vitest";
import { createNetwork, project, spinAngle } from "./network";

const options = { nodeCount: 120, linksPerNode: 4, seed: 42 };

describe("createNetwork", () => {
  it("is deterministic for a seed", () => {
    const a = createNetwork(options);
    const b = createNetwork(options);
    expect(a.edges).toEqual(b.edges);
    expect(a.nodes[7]?.x).toBe(b.nodes[7]?.x);
    expect(createNetwork({ ...options, seed: 43 }).edges).not.toEqual(a.edges);
  });

  it("puts every node inside the unit sphere", () => {
    for (const n of createNetwork(options).nodes) {
      expect(Math.hypot(n.x, n.y, n.z)).toBeLessThanOrEqual(1);
    }
  });

  it("links each node to at least its nearest neighbours, without duplicates", () => {
    const { nodes, edges } = createNetwork(options);
    const keys = edges.map(([i, j]) => (i < j ? `${i}-${j}` : `${j}-${i}`));
    expect(new Set(keys).size).toBe(edges.length);
    for (const [i, j] of edges) expect(i).not.toBe(j);
    for (const n of nodes) expect(n.links.length).toBeGreaterThanOrEqual(options.linksPerNode);
    // Links are symmetric.
    nodes.forEach((n, i) => {
      for (const j of n.links) expect(nodes[j]?.links).toContain(i);
    });
  });
});

describe("project", () => {
  it("keeps the network on screen with depth in 0..1", () => {
    const network = createNetwork(options);
    const view = { width: 1440, height: 900, radius: 342 };
    for (const t of [0, 3.7, 120]) {
      project(network, t, view);
      for (const { screen } of network.nodes) {
        expect(screen.x).toBeGreaterThan(0);
        expect(screen.x).toBeLessThan(view.width);
        expect(screen.y).toBeGreaterThan(0);
        expect(screen.y).toBeLessThan(view.height);
        expect(screen.depth).toBeGreaterThanOrEqual(0);
        expect(screen.depth).toBeLessThanOrEqual(1);
      }
    }
  });

  it("floats: the centre moves over time", () => {
    const network = createNetwork(options);
    const view = { width: 800, height: 800, radius: 300 };
    const ys = [0, 1, 2, 3].map((t) => project(network, t, view).cy);
    expect(new Set(ys).size).toBeGreaterThan(1);
  });

  it("spins on its own: the picture changes with time alone", () => {
    const network = createNetwork(options);
    const view = { width: 800, height: 800, radius: 300 };
    project(network, 0, view);
    const before = network.nodes[0]?.screen.x;
    project(network, 5, view);
    expect(network.nodes[0]?.screen.x).not.toBe(before);
  });
});

describe("spinAngle", () => {
  it("makes one full turn every turnSeconds", () => {
    expect(spinAngle(0, 60)).toBe(0);
    expect(spinAngle(15, 60)).toBeCloseTo(Math.PI / 2); // a quarter turn
    expect(spinAngle(60, 60)).toBeCloseTo(Math.PI * 2);
    expect(spinAngle(60, 120)).toBeCloseTo(Math.PI); // slower spin: half a turn
  });
});
