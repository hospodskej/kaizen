import type { Activity } from "./activity";
import type { Frame, Network } from "./network";

const TAU = Math.PI * 2;
const COLOR = {
  edge: "90,170,255",
  node: "196,236,255",
  glow: "47,180,255",
  hot: "240,250,255",
} as const;

/** Draw one frame. Nodes must already be projected for time `t`. */
export function drawFrame(
  ctx: CanvasRenderingContext2D,
  network: Network,
  activity: Activity,
  frame: Frame,
  size: { width: number; height: number },
  t: number,
): void {
  const { cx, cy, scale } = frame;
  ctx.clearRect(0, 0, size.width, size.height);
  ctx.globalCompositeOperation = "lighter";

  // A faint glow where the network lives.
  const halo = ctx.createRadialGradient(cx, cy, 0, cx, cy, scale * 1.4);
  halo.addColorStop(0, `rgba(${COLOR.glow},0.14)`);
  halo.addColorStop(1, `rgba(${COLOR.glow},0)`);
  ctx.fillStyle = halo;
  ctx.fillRect(0, 0, size.width, size.height);

  // Links, brighter when near.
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

  // Signals in flight.
  for (const signal of activity.signals) {
    const a = network.nodes[signal.from]?.screen;
    const b = network.nodes[signal.to]?.screen;
    if (!a || !b) continue;
    const p = activity.progress(signal, t);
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

  // Nodes: depth gives size and brightness, charge makes them flare.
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

  ctx.globalCompositeOperation = "source-over";
}
