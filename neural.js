/* A floating neural network. No purpose. */
(() => {
  "use strict";

  const canvas = document.getElementById("net");
  const ctx = canvas.getContext("2d");
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const TAU = Math.PI * 2;

  const NODE_COUNT = 170;
  const LINKS_PER_NODE = 4;
  const SIGNAL_SECONDS = 0.85;
  const CASCADE_CHANCE = 0.42; // chance an arriving signal fires onward
  const COLOR = { edge: "90,170,255", node: "196,236,255", glow: "47,180,255", hot: "240,250,255" };

  // Seeded random so the network has the same shape on every load.
  let seed = 20261205;
  const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647;

  // Nodes spread through a sphere (slightly denser towards the edge).
  const nodes = Array.from({ length: NODE_COUNT }, () => {
    const u = rand() * 2 - 1;
    const theta = rand() * TAU;
    const r = 0.12 + 0.88 * Math.cbrt(rand());
    const k = Math.sqrt(1 - u * u);
    return {
      x: k * Math.cos(theta) * r,
      y: u * r * 0.9,
      z: k * Math.sin(theta) * r,
      phase: rand() * TAU,
      charge: 0, // brightens when a signal arrives, then fades
      links: [],
      screen: { x: 0, y: 0, depth: 0 },
    };
  });

  // Connect each node to its nearest neighbours.
  const edges = [];
  const seen = new Set();
  nodes.forEach((a, i) => {
    nodes
      .map((b, j) => ({ j, d: (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2 }))
      .filter((o) => o.j !== i)
      .sort((m, n) => m.d - n.d)
      .slice(0, LINKS_PER_NODE)
      .forEach(({ j }) => {
        const key = i < j ? `${i}-${j}` : `${j}-${i}`;
        if (seen.has(key)) return;
        seen.add(key);
        edges.push([i, j]);
        a.links.push(j);
        nodes[j].links.push(i);
      });
  });

  const signals = []; // { from, to, born }
  let width = 0, height = 0, radius = 0;
  let tiltX = 0, tiltY = 0, targetTiltX = 0, targetTiltY = 0;
  let lastSpark = 0;

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    width = window.innerWidth;
    height = window.innerHeight;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    radius = Math.min(width, height) * 0.38;
    if (reduceMotion) draw(4);
  }

  function fire(from, now) {
    const node = nodes[from];
    if (!node.links.length) return;
    const to = node.links[Math.floor(Math.random() * node.links.length)];
    signals.push({ from, to, born: now });
  }

  function project(t) {
    const spin = t * 0.11 + tiltY;
    const tilt = 0.32 + Math.sin(t * 0.17) * 0.1 + tiltX;
    const cosS = Math.cos(spin), sinS = Math.sin(spin);
    const cosT = Math.cos(tilt), sinT = Math.sin(tilt);
    // Floating: a slow bob and a breath.
    const cx = width / 2;
    const cy = height / 2 + Math.sin(t * 0.45) * radius * 0.04;
    const scale = radius * (1 + Math.sin(t * 0.3) * 0.025);
    for (const n of nodes) {
      const x1 = n.x * cosS - n.z * sinS;
      const z1 = n.x * sinS + n.z * cosS;
      const y1 = n.y * cosT - z1 * sinT;
      const z2 = n.y * sinT + z1 * cosT;
      const persp = 1.9 / (2.7 - z2);
      n.screen.x = cx + x1 * persp * scale;
      n.screen.y = cy + y1 * persp * scale;
      n.screen.depth = (z2 + 1) / 2; // 0 = far, 1 = near
    }
    return { cx, cy, scale };
  }

  function draw(t, dt = 0) {
    ctx.clearRect(0, 0, width, height);
    const { cx, cy, scale } = project(t);
    ctx.globalCompositeOperation = "lighter";

    // A faint glow where the network lives.
    const halo = ctx.createRadialGradient(cx, cy, 0, cx, cy, scale * 1.4);
    halo.addColorStop(0, `rgba(${COLOR.glow},0.14)`);
    halo.addColorStop(1, `rgba(${COLOR.glow},0)`);
    ctx.fillStyle = halo;
    ctx.fillRect(0, 0, width, height);

    // Connections, brighter when near.
    ctx.lineWidth = 0.8;
    for (const [i, j] of edges) {
      const a = nodes[i].screen, b = nodes[j].screen;
      const depth = (a.depth + b.depth) / 2;
      ctx.strokeStyle = `rgba(${COLOR.edge},${0.08 + 0.42 * depth * depth})`;
      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.lineTo(b.x, b.y);
      ctx.stroke();
    }

    // Signals travel along connections; some keep going when they arrive.
    for (let k = signals.length - 1; k >= 0; k--) {
      const s = signals[k];
      const progress = (t - s.born) / SIGNAL_SECONDS;
      if (progress >= 1) {
        signals.splice(k, 1);
        nodes[s.to].charge = 1;
        if (!reduceMotion && Math.random() < CASCADE_CHANCE && signals.length < 90) fire(s.to, t);
        continue;
      }
      const a = nodes[s.from].screen, b = nodes[s.to].screen;
      const x = a.x + (b.x - a.x) * progress;
      const y = a.y + (b.y - a.y) * progress;
      const size = 3 + 5 * ((a.depth + b.depth) / 2);
      const g = ctx.createRadialGradient(x, y, 0, x, y, size);
      g.addColorStop(0, `rgba(${COLOR.hot},0.95)`);
      g.addColorStop(1, `rgba(${COLOR.glow},0)`);
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(x, y, size, 0, TAU);
      ctx.fill();
    }

    // Nodes: depth gives size and brightness; charge makes them flare.
    for (const n of nodes) {
      const { x, y, depth } = n.screen;
      const flicker = 0.7 + 0.3 * Math.sin(t * 1.8 + n.phase);
      const r = 0.7 + 2 * depth + 3 * n.charge;
      if (n.charge > 0.05) {
        const g = ctx.createRadialGradient(x, y, 0, x, y, r * 4);
        g.addColorStop(0, `rgba(${COLOR.glow},${0.5 * n.charge})`);
        g.addColorStop(1, `rgba(${COLOR.glow},0)`);
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(x, y, r * 4, 0, TAU);
        ctx.fill();
      }
      ctx.fillStyle = `rgba(${COLOR.node},${(0.3 + 0.7 * depth) * flicker})`;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, TAU);
      ctx.fill();
      n.charge = Math.max(0, n.charge - dt * 1.6);
    }
    ctx.globalCompositeOperation = "source-over";
  }

  let running = false;
  let last = 0;
  function loop(ms) {
    if (!running) return;
    const t = ms / 1000;
    const dt = Math.min(0.05, t - last || 0);
    last = t;
    tiltX += (targetTiltX - tiltX) * Math.min(1, dt * 2.5);
    tiltY += (targetTiltY - tiltY) * Math.min(1, dt * 2.5);
    if (t - lastSpark > 0.25) {
      lastSpark = t;
      fire(Math.floor(Math.random() * nodes.length), t);
    }
    draw(t, dt);
    window.requestAnimationFrame(loop);
  }

  function setRunning(on) {
    if (on && !running) {
      running = true;
      window.requestAnimationFrame(loop);
    } else if (!on) {
      running = false;
    }
  }

  window.addEventListener("resize", resize);
  if (window.matchMedia("(pointer: fine)").matches) {
    window.addEventListener("pointermove", (e) => {
      targetTiltY = (e.clientX / width - 0.5) * 0.6;
      targetTiltX = (e.clientY / height - 0.5) * 0.4;
    }, { passive: true });
  }
  document.addEventListener("visibilitychange", () => setRunning(!document.hidden && !reduceMotion));

  resize();
  if (reduceMotion) {
    draw(4);
  } else {
    setRunning(true);
  }
})();
