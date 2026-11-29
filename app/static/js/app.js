/* Kaizen client glue. No inline scripts (strict CSP): everything is wired from here. */
(() => {
  "use strict";

  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  function massChart(root) {
    const canvas = root.querySelector("#mass-chart");
    const dataEl = root.querySelector("#mass-data");
    if (!canvas || !dataEl || !window.Chart || canvas.dataset.ready) return;
    canvas.dataset.ready = "1";
    const d = JSON.parse(dataEl.textContent);
    const amber = css("--amber");
    const dim = css("--dim");
    const line = css("--line");
    const mono = css("--f-mono");
    new window.Chart(canvas, {
      type: "line",
      data: {
        labels: d.labels,
        datasets: [
          {
            label: "7-day avg", data: d.avg, borderColor: amber, borderWidth: 2,
            pointRadius: 0, tension: 0.35, fill: { target: "start", above: "rgba(255,178,36,0.06)" },
          },
          {
            label: "Weigh-in", data: d.values, borderColor: "transparent", showLine: false,
            pointRadius: 2, pointBackgroundColor: dim, pointHoverRadius: 4, spanGaps: true,
          },
        ],
      },
      options: {
        responsive: true, maintainAspectRatio: false, animation: { duration: 500 },
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "#0a0c0b", borderColor: amber, borderWidth: 1, cornerRadius: 0,
            titleFont: { family: mono }, bodyFont: { family: mono },
            callbacks: { label: (c) => (c.parsed.y == null ? null : `${c.dataset.label}: ${c.parsed.y.toFixed(1)} kg`) },
          },
        },
        scales: {
          x: { grid: { color: line, drawTicks: false }, border: { display: false },
               ticks: { color: dim, font: { family: mono, size: 10 }, maxTicksLimit: 6, maxRotation: 0 } },
          y: { grid: { color: line, drawTicks: false }, border: { display: false }, grace: "5%",
               ticks: { color: dim, font: { family: mono, size: 10 }, maxTicksLimit: 5, padding: 6 } },
        },
      },
    });
  }


  /* ---- Assistant core: rings, orbiting particles and a rotating 3D neural mesh ---- */
  function core(canvas) {
    if (canvas.dataset.ready) return;
    canvas.dataset.ready = "1";
    const ctx = canvas.getContext("2d");
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const alert = canvas.dataset.alert === "1";
    const TAU = Math.PI * 2;
    let seed = 20240917;
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;

    // Neural mesh: nodes inside a sphere, linked to nearest neighbours.
    const nodes = [];
    for (let i = 0; i < 96; i++) {
      const u = rnd() * 2 - 1;
      const th = rnd() * TAU;
      const rr = 0.35 + 0.65 * Math.sqrt(rnd());
      const k = Math.sqrt(1 - u * u);
      nodes.push({ x: k * Math.cos(th) * rr, y: u * rr * 0.92, z: k * Math.sin(th) * rr, ph: rnd() * TAU, p: { x: 0, y: 0, d: 0 } });
    }
    const edges = [];
    const seen = new Set();
    nodes.forEach((a, i) => {
      nodes
        .map((b, j) => ({ j, d: (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2 }))
        .filter((o) => o.j !== i)
        .sort((m, n) => m.d - n.d)
        .slice(0, 3)
        .forEach(({ j }) => {
          const key = i < j ? `${i}-${j}` : `${j}-${i}`;
          if (!seen.has(key)) { seen.add(key); edges.push([i, j]); }
        });
    });
    const parts = Array.from({ length: 170 }, () => ({
      r: 0.64 + rnd() * 0.32, a: rnd() * TAU, s: (rnd() - 0.5) * 0.35, size: 0.4 + rnd() * 1.5, tw: rnd() * TAU,
    }));
    const arcs = [[0, 0.8], [1.1, 2.5], [3.0, 3.25], [3.6, 5.2], [5.5, 5.9]];
    // Fragmented light: short arc streaks drifting at different radii and speeds.
    const streaks = Array.from({ length: 70 }, () => ({
      r: 0.5 + rnd() * 0.42, a: rnd() * TAU, len: 0.03 + rnd() * 0.22, s: (rnd() - 0.5) * 0.3,
      w: 0.6 + rnd() * 2.2, al: 0.12 + rnd() * 0.45, tw: rnd() * TAU,
    }));
    const pulses = [];
    let lastPulse = 0;

    const AMB = "255,178,36";
    const GOLD = "255,214,128";
    const CYAN = "86,196,214";
    const RED = "255,91,74";
    let W = 0, H = 0, R = 0, cx = 0, cy = 0;

    function resize() {
      const b = canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      W = b.width; H = b.height;
      canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      R = Math.min(W, H) / 2; cx = W / 2; cy = H / 2;
      if (reduce) frame(4000);
    }

    function ring(r, alpha, width) {
      ctx.strokeStyle = `rgba(${AMB},${alpha})`; ctx.lineWidth = width;
      ctx.beginPath(); ctx.arc(cx, cy, r, 0, TAU); ctx.stroke();
    }

    function frame(t) {
      const s = t / 1000;
      ctx.clearRect(0, 0, W, H);
      if (!R) return;

      const glow = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 0.75);
      glow.addColorStop(0, `rgba(${alert ? "255,140,60" : AMB},0.20)`);
      glow.addColorStop(0.5, `rgba(${AMB},0.05)`);
      glow.addColorStop(1, `rgba(${AMB},0)`);
      ctx.fillStyle = glow; ctx.fillRect(0, 0, W, H);
      ctx.globalCompositeOperation = "lighter";

      // Outer tick ring
      ring(R * 0.97, 0.12, 1);
      const rot = s * 0.04;
      for (let i = 0; i < 144; i++) {
        const a = rot + (i / 144) * TAU;
        const major = i % 12 === 0;
        const r1 = R * 0.93, r2 = r1 - R * (major ? 0.055 : 0.022);
        ctx.strokeStyle = `rgba(${AMB},${major ? 0.55 : 0.22})`; ctx.lineWidth = major ? 1.5 : 1;
        ctx.beginPath(); ctx.moveTo(cx + r1 * Math.cos(a), cy + r1 * Math.sin(a));
        ctx.lineTo(cx + r2 * Math.cos(a), cy + r2 * Math.sin(a)); ctx.stroke();
      }
      // Segmented arcs, counter-rotating
      ctx.lineCap = "butt";
      const rot2 = -s * 0.11;
      arcs.forEach(([a0, a1], i) => {
        const col = i === 3 && alert ? RED : AMB;
        ctx.strokeStyle = `rgba(${col},0.10)`; ctx.lineWidth = R * 0.06;
        ctx.beginPath(); ctx.arc(cx, cy, R * 0.83, rot2 + a0, rot2 + a1); ctx.stroke();
        ctx.strokeStyle = `rgba(${col},0.55)`; ctx.lineWidth = R * 0.018;
        ctx.beginPath(); ctx.arc(cx, cy, R * 0.83, rot2 + a0, rot2 + a1); ctx.stroke();
      });
      // Light streaks
      streaks.forEach((k) => {
        const a = k.a + s * k.s;
        const al = k.al * (0.6 + 0.4 * Math.sin(s * 0.9 + k.tw));
        ctx.strokeStyle = `rgba(${AMB},${al * 0.25})`; ctx.lineWidth = k.w * 3;
        ctx.beginPath(); ctx.arc(cx, cy, R * k.r, a, a + k.len); ctx.stroke();
        ctx.strokeStyle = `rgba(${GOLD},${al})`; ctx.lineWidth = k.w;
        ctx.beginPath(); ctx.arc(cx, cy, R * k.r, a, a + k.len); ctx.stroke();
      });
      // Dotted ring
      for (let i = 0; i < 96; i++) {
        const a = (i / 96) * TAU + s * 0.02;
        ctx.fillStyle = `rgba(${AMB},${i % 8 === 0 ? 0.6 : 0.2})`;
        ctx.fillRect(cx + R * 0.76 * Math.cos(a) - 0.75, cy + R * 0.76 * Math.sin(a) - 0.75, 1.5, 1.5);
      }
      // Scanning arc with bright head
      const head = s * 0.6;
      const sweep = ctx.createConicGradient ? ctx.createConicGradient(head - 1.2, cx, cy) : null;
      if (sweep) {
        sweep.addColorStop(0, `rgba(${AMB},0)`); sweep.addColorStop(0.19, `rgba(${GOLD},0.7)`); sweep.addColorStop(0.2, `rgba(${AMB},0)`);
        ctx.strokeStyle = sweep;
      } else {
        ctx.strokeStyle = `rgba(${AMB},0.4)`;
      }
      ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(cx, cy, R * 0.7, head - 1.2, head); ctx.stroke();

      // Orbiting particles
      parts.forEach((p) => {
        const a = p.a + s * p.s;
        const tw = 0.35 + 0.65 * Math.abs(Math.sin(s * 1.3 + p.tw));
        ctx.fillStyle = `rgba(${GOLD},${0.55 * tw})`;
        ctx.beginPath(); ctx.arc(cx + R * p.r * Math.cos(a), cy + R * p.r * Math.sin(a), p.size, 0, TAU); ctx.fill();
      });

      // Neural mesh (3D rotation + perspective)
      const ry = s * 0.16, tilt = 0.38 + Math.sin(s * 0.13) * 0.08;
      const cy1 = Math.cos(ry), sy1 = Math.sin(ry), ct = Math.cos(tilt), st = Math.sin(tilt);
      const Rm = R * 0.6;
      nodes.forEach((n) => {
        const x2 = n.x * cy1 - n.z * sy1;
        const z2 = n.x * sy1 + n.z * cy1;
        const y2 = n.y * ct - z2 * st;
        const z3 = n.y * st + z2 * ct;
        const f = 1.9 / (2.7 - z3);
        n.p.x = cx + x2 * f * Rm; n.p.y = cy + y2 * f * Rm; n.p.d = (z3 + 1) / 2;
      });
      ctx.lineWidth = 0.8;
      edges.forEach(([i, j]) => {
        const a = nodes[i].p, b = nodes[j].p;
        ctx.strokeStyle = `rgba(${CYAN},${0.06 + 0.3 * ((a.d + b.d) / 2) ** 2})`;
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
      });
      nodes.forEach((n) => {
        const fl = 0.55 + 0.45 * Math.sin(s * 2.1 + n.ph);
        ctx.fillStyle = `rgba(${GOLD},${(0.25 + 0.75 * n.p.d) * fl})`;
        ctx.beginPath(); ctx.arc(n.p.x, n.p.y, 0.6 + 1.8 * n.p.d, 0, TAU); ctx.fill();
      });

      // Signals travelling along synapses
      if (!reduce && t - lastPulse > 110) {
        lastPulse = t;
        pulses.push({ e: edges[Math.floor(Math.random() * edges.length)], t0: s, red: alert && Math.random() < 0.15 });
      }
      for (let k = pulses.length - 1; k >= 0; k--) {
        const p = pulses[k];
        const q = (s - p.t0) / 0.9;
        if (q >= 1) { pulses.splice(k, 1); continue; }
        const a = nodes[p.e[0]].p, b = nodes[p.e[1]].p;
        const x = a.x + (b.x - a.x) * q, y = a.y + (b.y - a.y) * q;
        const g2 = ctx.createRadialGradient(x, y, 0, x, y, 7);
        g2.addColorStop(0, `rgba(${p.red ? RED : GOLD},0.95)`); g2.addColorStop(1, `rgba(${p.red ? RED : AMB},0)`);
        ctx.fillStyle = g2; ctx.beginPath(); ctx.arc(x, y, 7, 0, TAU); ctx.fill();
      }

      // Hub
      const beat = 1 + 0.08 * Math.sin(s * 2.4);
      const hub = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 0.16 * beat);
      hub.addColorStop(0, "rgba(255,246,220,0.9)");
      hub.addColorStop(0.25, `rgba(${GOLD},0.55)`);
      hub.addColorStop(1, `rgba(${AMB},0)`);
      ctx.fillStyle = hub; ctx.beginPath(); ctx.arc(cx, cy, R * 0.16 * beat, 0, TAU); ctx.fill();
      ctx.globalCompositeOperation = "source-over";
    }

    let running = false;
    let visible = true;
    function loop(t) {
      if (!running) return;
      frame(t);
      window.requestAnimationFrame(loop);
    }
    function update() {
      const should = visible && !document.hidden && !reduce;
      if (should && !running) { running = true; window.requestAnimationFrame(loop); }
      if (!should) running = false;
    }
    new ResizeObserver(resize).observe(canvas);
    resize();
    if (reduce) { frame(4000); return; }
    new IntersectionObserver((es) => { visible = es[0].isIntersecting; update(); }).observe(canvas);
    document.addEventListener("visibilitychange", update);
    update();
  }

  function clock() {
    const els = document.querySelectorAll("[data-clock]");
    if (!els.length) return;
    const tick = () => {
      const d = new Date();
      const v = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
      els.forEach((e) => { e.textContent = v; });
    };
    window.setInterval(tick, 15000);
  }

  function init(root) {
    massChart(root);
    root.querySelectorAll("[data-core]").forEach(core);
  }

  document.addEventListener("DOMContentLoaded", () => { init(document); clock(); });
  document.addEventListener("htmx:afterSettle", (e) => init(e.target));
})();
