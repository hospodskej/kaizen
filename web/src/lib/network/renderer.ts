// renderer.ts: draws one frame of the network on an HTML <canvas>.
//
// A canvas is a pixel surface you paint with commands: set a colour, describe a shape
// (a path), then stroke (outline) or fill it. Nothing is remembered between frames; we
// clear and repaint everything about 60 times per second.

import type { Activity } from "./activity";
import type { Frame, Network } from "./network";

const TAU = Math.PI * 2;

// RGB colour components, filled into "rgba(r,g,b,alpha)" strings below.
// `as const` makes the object deeply read-only.
const COLOR = {
  edge: "90,170,255",
  node: "196,236,255",
  glow: "47,180,255",
  hot: "240,250,255",
} as const;

/** Draw one frame. Nodes must already be projected for time `t` (see network.project). */
export function drawFrame(
  ctx: CanvasRenderingContext2D,
  network: Network,
  activity: Activity,
  frame: Frame,
  size: { width: number; height: number }, // an inline object type
  t: number,
): void {
  const { cx, cy, scale } = frame;
  ctx.clearRect(0, 0, size.width, size.height);

  // "lighter" blending adds colours together where shapes overlap, which makes glows
  // stack up brighter, like light does.
  ctx.globalCompositeOperation = "lighter";

  // A faint glow where the network lives: a radial gradient from blue to transparent.
  const halo = ctx.createRadialGradient(cx, cy, 0, cx, cy, scale * 1.4);
  halo.addColorStop(0, `rgba(${COLOR.glow},0.14)`);
  halo.addColorStop(1, `rgba(${COLOR.glow},0)`);
  ctx.fillStyle = halo;
  ctx.fillRect(0, 0, size.width, size.height);

  // Links: straight lines, more opaque when closer to the viewer (gives depth).
  ctx.lineWidth = 0.8;
  for (const [i, j] of network.edges) {
    const a = network.nodes[i]?.screen;
    const b = network.nodes[j]?.screen;
    if (!a || !b) continue;
    const depth = (a.depth + b.depth) / 2;
    ctx.strokeStyle = `rgba(${COLOR.edge},${0.08 + 0.42 * depth * depth})`;
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.stroke();
  }

  // Signals in flight: a small glowing dot partway along its link.
  for (const signal of activity.signals) {
    const a = network.nodes[signal.from]?.screen;
    const b = network.nodes[signal.to]?.screen;
    if (!a || !b) continue;
    const p = activity.progress(signal, t);
    // Linear interpolation ("lerp"): the point p of the way from a to b.
    const x = a.x + (b.x - a.x) * p;
    const y = a.y + (b.y - a.y) * p;
    const radius = 3 + 5 * ((a.depth + b.depth) / 2);
    const glow = ctx.createRadialGradient(x, y, 0, x, y, radius);
    glow.addColorStop(0, `rgba(${COLOR.hot},0.95)`);
    glow.addColorStop(1, `rgba(${COLOR.glow},0)`);
    ctx.fillStyle = glow;
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, TAU);
    ctx.fill();
  }

  // Nodes: nearer nodes are bigger and brighter; charged nodes flare with a halo.
  for (const node of network.nodes) {
    const { x, y, depth } = node.screen;
    const flicker = 0.7 + 0.3 * Math.sin(t * 1.8 + node.phase);
    const radius = 0.7 + 2 * depth + 3 * node.charge;
    if (node.charge > 0.05) {
      const flare = ctx.createRadialGradient(x, y, 0, x, y, radius * 4);
      flare.addColorStop(0, `rgba(${COLOR.glow},${0.5 * node.charge})`);
      flare.addColorStop(1, `rgba(${COLOR.glow},0)`);
      ctx.fillStyle = flare;
      ctx.beginPath();
      ctx.arc(x, y, radius * 4, 0, TAU);
      ctx.fill();
    }
    ctx.fillStyle = `rgba(${COLOR.node},${(0.3 + 0.7 * depth) * flicker})`;
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, TAU);
    ctx.fill();
  }

  // Reset blending so anything drawn after us behaves normally.
  ctx.globalCompositeOperation = "source-over";
}
