// renderer.ts: draws one frame of the network on an HTML <canvas>.
//
// A canvas is a pixel surface you paint with commands: set a colour, describe a shape
// (a path), then stroke (outline) or fill it. Nothing is remembered between frames; we
// clear and repaint everything about 60 times per second.

import type { Activity } from "./activity";
import type { Network } from "./network";
import type { Palette } from "./palette";

const TAU = Math.PI * 2;

/** A node to mark as the open segment's: a pulsing ring and a label. */
export interface Highlight {
  node: number; // index into network.nodes
  label: string;
  /** 0 = invisible, 1 = fully shown; fades the mark in and out. */
  amount: number;
}

/** Draw one frame. Nodes must already be projected for time `t` (see network.project). */
export function drawFrame(
  ctx: CanvasRenderingContext2D,
  network: Network,
  activity: Activity,
  palette: Palette, // colours, from the theme (see palette.ts)
  size: { width: number; height: number }, // an inline object type
  t: number,
  highlight: Highlight | null = null,
): void {
  ctx.clearRect(0, 0, size.width, size.height);

  // "lighter" blending adds colours together where shapes overlap, which makes glows
  // stack up brighter, like light does.
  ctx.globalCompositeOperation = "lighter";

  // Links: straight lines, more opaque when closer to the viewer (gives depth).
  ctx.lineWidth = 0.8;
  for (const [i, j] of network.edges) {
    const a = network.nodes[i]?.screen;
    const b = network.nodes[j]?.screen;
    if (!a || !b) continue;
    const depth = (a.depth + b.depth) / 2;
    ctx.strokeStyle = `rgba(${palette.edge},${0.08 + 0.42 * depth * depth})`;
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
    glow.addColorStop(0, `rgba(${palette.hot},0.95)`);
    glow.addColorStop(1, `rgba(${palette.glow},0)`);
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
      flare.addColorStop(0, `rgba(${palette.glow},${0.5 * node.charge})`);
      flare.addColorStop(1, `rgba(${palette.glow},0)`);
      ctx.fillStyle = flare;
      ctx.beginPath();
      ctx.arc(x, y, radius * 4, 0, TAU);
      ctx.fill();
    }
    ctx.fillStyle = `rgba(${palette.node},${(0.3 + 0.7 * depth) * flicker})`;
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, TAU);
    ctx.fill();
  }

  // Reset blending so anything drawn after us behaves normally.
  ctx.globalCompositeOperation = "source-over";

  if (highlight && highlight.amount > 0) drawHighlight(ctx, network, palette, highlight, t);
}

/** The open segment's mark: two rings around its node (one pulsing) and its name. */
function drawHighlight(
  ctx: CanvasRenderingContext2D,
  network: Network,
  palette: Palette,
  { node, label, amount }: Highlight, // destructuring right in the parameter list
  t: number,
): void {
  const screen = network.nodes[node]?.screen;
  if (!screen) return;
  const { x, y } = screen;
  const pulse = 0.5 + 0.5 * Math.sin(t * 2.4); // 0..1, about every 2.6 s

  ctx.lineWidth = 1.2;
  ctx.strokeStyle = `rgba(${palette.glow},${0.9 * amount})`;
  ctx.beginPath();
  ctx.arc(x, y, 9, 0, TAU);
  ctx.stroke();

  ctx.lineWidth = 1;
  ctx.strokeStyle = `rgba(${palette.glow},${(0.15 + 0.35 * pulse) * amount})`;
  ctx.beginPath();
  ctx.arc(x, y, 15 + 6 * pulse, 0, TAU);
  ctx.stroke();

  // A short leader line up and to the right, then the label, like an instrument readout.
  ctx.strokeStyle = `rgba(${palette.edge},${0.6 * amount})`;
  ctx.beginPath();
  ctx.moveTo(x + 7, y - 7);
  ctx.lineTo(x + 26, y - 26);
  ctx.lineTo(x + 34, y - 26);
  ctx.stroke();
  ctx.fillStyle = `rgba(${palette.node},${0.95 * amount})`;
  ctx.font = "600 12px ui-monospace, Menlo, Consolas, monospace";
  ctx.textBaseline = "middle";
  ctx.fillText(label, x + 38, y - 26);
}
