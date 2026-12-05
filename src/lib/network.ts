import { createRandom } from "./random";

export interface ScreenPoint {
  x: number;
  y: number;
  /** 0 = far side of the sphere, 1 = nearest to the viewer. */
  depth: number;
}

export interface NetworkNode {
  x: number;
  y: number;
  z: number;
  /** Offset for the gentle per-node flicker. */
  phase: number;
  /** 1 right after a signal arrives, decays to 0. */
  charge: number;
  links: number[];
  screen: ScreenPoint;
}

export type Edge = readonly [number, number];

export interface Network {
  nodes: NetworkNode[];
  edges: Edge[];
}

export interface NetworkOptions {
  nodeCount: number;
  linksPerNode: number;
  seed: number;
}

export interface View {
  width: number;
  height: number;
  /** Radius of the sphere on screen, in CSS pixels. */
  radius: number;
  /** Extra rotation from the pointer, in radians. */
  tiltX: number;
  tiltY: number;
}

export interface Frame {
  cx: number;
  cy: number;
  scale: number;
}

const TAU = Math.PI * 2;

/** Nodes spread through a sphere, each linked to its nearest neighbours. */
export function createNetwork({ nodeCount, linksPerNode, seed }: NetworkOptions): Network {
  const random = createRandom(seed);
  const nodes: NetworkNode[] = Array.from({ length: nodeCount }, () => {
    const u = random() * 2 - 1;
    const theta = random() * TAU;
    const r = 0.12 + 0.88 * Math.cbrt(random());
    const k = Math.sqrt(1 - u * u);
    return {
      x: k * Math.cos(theta) * r,
      y: u * r * 0.9,
      z: k * Math.sin(theta) * r,
      phase: random() * TAU,
      charge: 0,
      links: [],
      screen: { x: 0, y: 0, depth: 0 },
    };
  });

  const edges: Edge[] = [];
  const seen = new Set<string>();
  nodes.forEach((a, i) => {
    const nearest = nodes
      .map((b, j) => ({ j, d: (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2 }))
      .filter((o) => o.j !== i)
      .sort((m, n) => m.d - n.d)
      .slice(0, linksPerNode);
    for (const { j } of nearest) {
      const key = i < j ? `${i}-${j}` : `${j}-${i}`;
      if (seen.has(key)) continue;
      seen.add(key);
      edges.push([i, j]);
      a.links.push(j);
      nodes[j]?.links.push(i);
    }
  });

  return { nodes, edges };
}

/** Rotate, float and project every node to screen space for time `t` (seconds). */
export function project(network: Network, t: number, view: View): Frame {
  const spin = t * 0.11 + view.tiltY;
  const tilt = 0.32 + Math.sin(t * 0.17) * 0.1 + view.tiltX;
  const cosS = Math.cos(spin);
  const sinS = Math.sin(spin);
  const cosT = Math.cos(tilt);
  const sinT = Math.sin(tilt);
  // Floating: a slow bob and a breath.
  const cx = view.width / 2;
  const cy = view.height / 2 + Math.sin(t * 0.45) * view.radius * 0.04;
  const scale = view.radius * (1 + Math.sin(t * 0.3) * 0.025);

  for (const n of network.nodes) {
    const x1 = n.x * cosS - n.z * sinS;
    const z1 = n.x * sinS + n.z * cosS;
    const y1 = n.y * cosT - z1 * sinT;
    const z2 = n.y * sinT + z1 * cosT;
    const perspective = 1.9 / (2.7 - z2);
    n.screen.x = cx + x1 * perspective * scale;
    n.screen.y = cy + y1 * perspective * scale;
    n.screen.depth = (z2 + 1) / 2;
  }
  return { cx, cy, scale };
}
