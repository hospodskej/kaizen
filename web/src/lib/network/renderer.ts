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

/**
 * Paint the background: fill with `color`, then copy the pre-rendered glow image (see
 * glow.ts) centred on the network. This covers every pixel, so it also erases the previous
 * frame.
 */
export function drawBackdrop(
  ctx: CanvasRenderingContext2D,
  size: { width: number; height: number }, // an inline object type
  color: string,
  glow: HTMLCanvasElement,
  frame: Frame,
): void {
  ctx.globalCompositeOperation = "source-over"; // normal painting: new pixels replace old
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, size.width, size.height);

  // The glow's dither pattern only works if each of its pixels lands on exactly one
  // screen pixel: scaling or a half-pixel offset would blur the noise and bring the bands
  // back. So switch from CSS pixels to real device pixels (an identity transform), draw at
  // whole-number positions, then restore the previous transform.
  const transform = ctx.getTransform();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  const x = Math.round(frame.cx * transform.a - glow.width / 2);
  const y = Math.round(frame.cy * transform.d - glow.height / 2);
  ctx.drawImage(glow, x, y);
  ctx.setTransform(transform);
}

/**
 * Draw the network on top of the backdrop. Nodes must already be projected for time `t`
 * (see network.project).
 */
export function drawFrame(
  ctx: CanvasRenderingContext2D,
  network: Network,
  activity: Activity,
  t: number,
): void {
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
