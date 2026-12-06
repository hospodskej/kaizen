// network.ts: builds the neural network's shape and projects it from 3D onto the screen.
//
// This file has no Svelte and no canvas code: just data and math. Keeping logic separate
// from drawing and from the UI framework makes it easy to test and to reuse.

import type { Orientation } from "./camera";
import { createRandom } from "./random";

// An `interface` describes the shape of an object: which fields it has and their types.
export interface ScreenPoint {
  x: number;
  y: number;
  /** 0 = far side of the sphere, 1 = nearest to the viewer. */
  depth: number;
}

export interface NetworkNode {
  // Position in 3D, inside a sphere of radius 1 centred on (0, 0, 0).
  x: number;
  y: number;
  z: number;
  /** Offset for the gentle per-node flicker, so nodes don't all pulse together. */
  phase: number;
  /** 1 right after a signal arrives, fading back to 0. */
  charge: number;
  /** Indexes of the nodes this one is linked to. */
  links: number[];
  /** Where the node appears on screen this frame (filled in by project()). */
  screen: ScreenPoint;
}

// A `type` alias. `readonly [number, number]` is a tuple: exactly two numbers (the indexes
// of the two linked nodes) that can't be changed after creation.
export type Edge = readonly [number, number];

export interface Network {
  nodes: NetworkNode[]; // `Type[]` means "array of Type"
  edges: Edge[];
}

export interface NetworkOptions {
  nodeCount: number;
  linksPerNode: number;
  seed: number;
}

/** What the camera needs to know to draw this frame. */
export interface View {
  width: number;
  height: number;
  /** Radius of the sphere on screen, in CSS pixels. */
  radius: number;
}

/** The sphere's centre and size on screen for one frame. */
export interface Frame {
  cx: number;
  cy: number;
  scale: number;
}

const TAU = Math.PI * 2; // a full circle in radians

/**
 * Places `nodeCount` nodes in a sphere and links each to its `linksPerNode` nearest
 * neighbours. The parameter list `{ nodeCount, linksPerNode, seed }` *destructures* the
 * options object: it pulls those three fields out into local variables.
 */
export function createNetwork({ nodeCount, linksPerNode, seed }: NetworkOptions): Network {
  const random = createRandom(seed);

  // Array.from({ length: n }, fn) builds an array of n items by calling fn for each.
  const nodes: NetworkNode[] = Array.from({ length: nodeCount }, () => {
    // Random point in a sphere: pick a height u in [-1, 1] and an angle theta, which gives
    // a direction, then a distance r from the centre. Using the cube root of a random
    // number for r spreads points evenly through the volume (otherwise they'd bunch up in
    // the middle). The 0.12 offset keeps a small hollow core.
    const u = random() * 2 - 1;
    const theta = random() * TAU;
    const r = 0.12 + 0.88 * Math.cbrt(random());
    const k = Math.sqrt(1 - u * u); // radius of the horizontal circle at height u
    return {
      x: k * Math.cos(theta) * r,
      y: u * r * 0.9, // squash vertically a little: looks better on wide screens
      z: k * Math.sin(theta) * r,
      phase: random() * TAU,
      charge: 0,
      links: [],
      screen: { x: 0, y: 0, depth: 0 },
    };
  });

  const edges: Edge[] = [];
  const seen = new Set<string>(); // a Set stores unique values: here, links already made
  nodes.forEach((a, i) => {
    // For node a: compute the (squared) distance to every other node, sort, keep the
    // closest few. Squared distance sorts the same as real distance and skips a sqrt.
    const nearest = nodes
      .map((b, j) => ({ j, d: (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2 }))
      .filter((o) => o.j !== i)
      .sort((m, n) => m.d - n.d)
      .slice(0, linksPerNode);

    for (const { j } of nearest) {
      // The same link can be found from both ends; a key like "3-17" deduplicates it.
      const key = i < j ? `${i}-${j}` : `${j}-${i}`; // `...${x}...` is a template string
      if (seen.has(key)) continue;
      seen.add(key);
      edges.push([i, j]);
      a.links.push(j);
      // `?.` (optional chaining) only calls push if nodes[j] exists. TypeScript insists
      // because of the noUncheckedIndexedAccess setting.
      nodes[j]?.links.push(i);
    }
  });

  return { nodes, edges };
}

/**
 * The node that points most nearly in `direction` (an x, y, z vector), among nodes near
 * the sphere's surface (at least `minRadius` from the centre), so it's clearly visible
 * when turned to the front. Segments use this to own a node: always the same one, since
 * the network is built from a fixed seed.
 */
export function nodeToward(
  network: Network,
  direction: readonly [number, number, number],
  minRadius = 0.6,
): number {
  const [dx, dy, dz] = direction; // *destructuring* an array into three variables
  const length = Math.hypot(dx, dy, dz) || 1;
  let best = 0;
  let bestAlignment = -Infinity;
  network.nodes.forEach((n, i) => {
    const r = Math.hypot(n.x, n.y, n.z);
    if (r < minRadius) return; // too deep inside the sphere
    // The *dot product* of two unit vectors is the cosine of the angle between them:
    // 1 = same direction, -1 = opposite.
    const alignment = (n.x * dx + n.y * dy + n.z * dz) / (r * length);
    if (alignment > bestAlignment) {
      bestAlignment = alignment;
      best = i;
    }
  });
  return best;
}

/**
 * Rotates (by the camera's `orientation`), floats and projects every node to screen
 * space at time `t` (in seconds). It updates each node's `screen` field in place and
 * returns the frame geometry.
 */
export function project(network: Network, orientation: Orientation, t: number, view: View): Frame {
  // Two rotation angles (see camera.ts): spin around the vertical axis, and tilt towards
  // the viewer.
  const { spin, tilt } = orientation;
  const cosS = Math.cos(spin);
  const sinS = Math.sin(spin);
  const cosT = Math.cos(tilt);
  const sinT = Math.sin(tilt);

  // Floating: the centre bobs up and down and the size "breathes" slightly over time.
  const cx = view.width / 2;
  const cy = view.height / 2 + Math.sin(t * 0.45) * view.radius * 0.04;
  const scale = view.radius * (1 + Math.sin(t * 0.3) * 0.025);

  for (const n of network.nodes) {
    // Rotate around the Y axis (spin), then around the X axis (tilt): standard 3D
    // rotation formulas.
    const x1 = n.x * cosS - n.z * sinS;
    const z1 = n.x * sinS + n.z * cosS;
    const y1 = n.y * cosT - z1 * sinT;
    const z2 = n.y * sinT + z1 * cosT;
    // Perspective: things closer to the viewer (bigger z) are drawn bigger and further
    // from the centre.
    const perspective = 1.9 / (2.7 - z2);
    n.screen.x = cx + x1 * perspective * scale;
    n.screen.y = cy + y1 * perspective * scale;
    n.screen.depth = (z2 + 1) / 2; // map z from [-1, 1] to [0, 1]
  }
  return { cx, cy, scale };
}
