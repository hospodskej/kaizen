// network.test.ts: unit tests for network.ts, run with `npm test`.
//
// describe() groups related tests; it() is one test; expect(x).toBe(y) checks a value.
// Tests check *behaviour* (what the code promises), not how it's implemented.
import { describe, expect, it } from "vitest";
import { createNetwork, nodeToward, project } from "./network";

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
  // A few different orientations, as the camera would produce them.
  const turns = [
    { spin: 0, tilt: 0.32 },
    { spin: 2.1, tilt: -0.4 },
    { spin: 5, tilt: 1.2 },
  ];

  it("keeps the network on screen with depth in 0..1, however it's turned", () => {
    const network = createNetwork(options);
    const view = { width: 1440, height: 900, radius: 342 };
    for (const [i, t] of [0, 3.7, 120].entries()) {
      project(network, turns[i]!, t, view);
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
    const ys = [0, 1, 2, 3].map((t) => project(network, turns[0]!, t, view).cy);
    expect(new Set(ys).size).toBeGreaterThan(1);
  });

  it("turns with the orientation", () => {
    const network = createNetwork(options);
    const view = { width: 800, height: 800, radius: 300 };
    project(network, turns[0]!, 0, view);
    const before = network.nodes[0]?.screen.x;
    project(network, turns[1]!, 0, view);
    expect(network.nodes[0]?.screen.x).not.toBe(before);
  });
});

describe("nodeToward", () => {
  it("picks a surface node pointing the given way", () => {
    const network = createNetwork(options);
    const index = nodeToward(network, [1, 0, 0]);
    const node = network.nodes[index]!;
    const r = Math.hypot(node.x, node.y, node.z);
    expect(r).toBeGreaterThanOrEqual(0.6);
    expect(node.x / r).toBeGreaterThan(0.8); // within about 37° of +x
  });

  it("always picks the same node for the same network and direction", () => {
    const a = nodeToward(createNetwork(options), [0.7, -0.2, 0.6]);
    const b = nodeToward(createNetwork(options), [0.7, -0.2, 0.6]);
    expect(a).toBe(b);
  });
});
