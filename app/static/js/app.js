/* Kaizen client glue. No inline scripts (strict CSP): everything is wired from here. */
(() => {
  "use strict";

  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  function massChart(root) {
    const canvas = root.querySelector("[data-mass-chart]");
    const dataEl = root.querySelector("[data-mass-data]");
    if (!canvas || !dataEl || !window.Chart || canvas.dataset.ready) return;
    canvas.dataset.ready = "1";
    const d = JSON.parse(dataEl.textContent);
    const amber = css("--accent");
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
            pointRadius: 0, tension: 0.35, fill: { target: "start", above: "rgba(47,180,255,0.07)" },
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
            backgroundColor: "#06090d", borderColor: amber, borderWidth: 1, cornerRadius: 0,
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
    const hero = canvas.dataset.mode === "hero"; // home page: the network is the page
    const TAU = Math.PI * 2;
    let seed = 20240917;
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;

    // Neural mesh: nodes inside a sphere, linked to nearest neighbours.
    const nodes = [];
    for (let i = 0; i < (hero ? 150 : 96); i++) {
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
    const parts = Array.from({ length: hero ? 110 : 170 }, () => ({
      r: 0.64 + rnd() * 0.32, a: rnd() * TAU, s: (rnd() - 0.5) * 0.35, size: 0.4 + rnd() * 1.5, tw: rnd() * TAU,
    }));
    const arcs = [[0, 0.8], [1.1, 2.5], [3.0, 3.25], [3.6, 5.2], [5.5, 5.9]];
    // Fragmented light: short arc streaks drifting at different radii and speeds.
    const streaks = Array.from({ length: hero ? 34 : 70 }, () => ({
      r: 0.5 + rnd() * 0.42, a: rnd() * TAU, len: 0.03 + rnd() * 0.22, s: (rnd() - 0.5) * 0.3,
      w: 0.6 + rnd() * 2.2, al: 0.12 + rnd() * 0.45, tw: rnd() * TAU, ion: rnd() < 0.25,
    }));
    // Lightning: short-lived jagged discharges from the hub towards the rings.
    const bolts = [];
    let nextBolt = 1.5;
    function makeBolt(s) {
      const a = Math.random() * TAU;
      const r1 = 0.12 + Math.random() * 0.1, r2 = 0.55 + Math.random() * 0.35;
      let pts = [[Math.cos(a) * r1, Math.sin(a) * r1], [Math.cos(a) * r2, Math.sin(a) * r2]];
      for (let level = 0, disp = 0.14; level < 5; level++, disp *= 0.55) {
        const next = [pts[0]];
        for (let i = 1; i < pts.length; i++) {
          const [x0, y0] = pts[i - 1], [x1, y1] = pts[i];
          const nx = -(y1 - y0), ny = x1 - x0, off = (Math.random() - 0.5) * disp;
          next.push([(x0 + x1) / 2 + nx * off, (y0 + y1) / 2 + ny * off], pts[i]);
        }
        pts = next;
      }
      // An occasional fork
      const fork = Math.random() < 0.6 ? pts.slice(Math.floor(pts.length * 0.4)).map(([x, y], i) => [x + i * 0.004 * Math.cos(a + 1.2), y + i * 0.004 * Math.sin(a + 1.2)]) : null;
      bolts.push({ pts, fork, t0: s, life: 0.16 + Math.random() * 0.14, red: alert && Math.random() < 0.3 });
    }
    function strokePath(pts) {
      ctx.beginPath();
      pts.forEach(([x, y], i) => (i ? ctx.lineTo(cx + x * R, cy + y * R) : ctx.moveTo(cx + x * R, cy + y * R)));
      ctx.stroke();
    }
    const pulses = [];
    let lastPulse = 0;

    // Electric palette: azure, white-hot cores, violet ionisation.
    const AMB = "47,180,255";
    const GOLD = "190,236,255";
    const CYAN = "120,170,255";
    const ION = "143,123,255";
    const RED = "255,90,95";
    let W = 0, H = 0, R = 0, cx = 0, cy = 0;
    // "Thinking" energy (0..1) rises while the assistant works; tilt follows the pointer.
    let energy = 0, energyTarget = 0, lastT = 0, phase = 0;
    let tiltX = 0, tiltY = 0, tiltTX = 0, tiltTY = 0;
    document.addEventListener("kaizen:thinking", (e) => { energyTarget = e.detail ? 1 : 0; });
    if (hero && window.matchMedia("(pointer: fine)").matches) {
      window.addEventListener("pointermove", (e) => {
        const b = canvas.getBoundingClientRect();
        tiltTY = Math.max(-1, Math.min(1, (e.clientX - (b.left + b.width / 2)) / b.width)) * 0.5;
        tiltTX = Math.max(-1, Math.min(1, (e.clientY - (b.top + b.height / 2)) / b.height)) * 0.35;
      }, { passive: true });
    }

    function resize() {
      const b = canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, hero ? 1.5 : 2);
      W = b.width; H = b.height;
      canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      R = Math.min(W, H) / 2; cx = W / 2; cy = H / 2;
      if (reduce) frame(4000);
    }

    const RING = hero ? 0.45 : 1; // quieter instrument rings when the network is the star
    function ring(r, alpha, width) {
      ctx.strokeStyle = `rgba(${AMB},${alpha * RING})`; ctx.lineWidth = width;
      ctx.beginPath(); ctx.arc(cx, cy, r, 0, TAU); ctx.stroke();
    }

    function frame(t) {
      const s = t / 1000;
      const dt = Math.min(0.05, Math.max(0, s - lastT));
      lastT = s;
      energy += (energyTarget - energy) * Math.min(1, dt * (energyTarget > energy ? 6 : 1.5));
      phase += dt * (1 + 2.5 * energy); // the mesh spins up while thinking
      tiltX += (tiltTX - tiltX) * Math.min(1, dt * 3);
      tiltY += (tiltTY - tiltY) * Math.min(1, dt * 3);
      ctx.clearRect(0, 0, W, H);
      if (!R) return;

      const glow = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 0.75);
      glow.addColorStop(0, `rgba(${AMB},0.22)`);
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
        ctx.strokeStyle = `rgba(${AMB},${(major ? 0.55 : 0.22) * RING})`; ctx.lineWidth = major ? 1.5 : 1;
        ctx.beginPath(); ctx.moveTo(cx + r1 * Math.cos(a), cy + r1 * Math.sin(a));
        ctx.lineTo(cx + r2 * Math.cos(a), cy + r2 * Math.sin(a)); ctx.stroke();
      }
      // Segmented arcs, counter-rotating
      ctx.lineCap = "butt";
      const rot2 = -s * 0.11;
      arcs.forEach(([a0, a1], i) => {
        const col = i === 3 && alert ? RED : AMB;
        ctx.strokeStyle = `rgba(${col},${0.10 * RING})`; ctx.lineWidth = R * 0.06;
        ctx.beginPath(); ctx.arc(cx, cy, R * 0.83, rot2 + a0, rot2 + a1); ctx.stroke();
        ctx.strokeStyle = `rgba(${col},${0.55 * RING})`; ctx.lineWidth = R * 0.018;
        ctx.beginPath(); ctx.arc(cx, cy, R * 0.83, rot2 + a0, rot2 + a1); ctx.stroke();
      });
      // Light streaks
      streaks.forEach((k) => {
        const a = k.a + s * k.s;
        const al = k.al * (0.6 + 0.4 * Math.sin(s * 0.9 + k.tw));
        ctx.strokeStyle = `rgba(${AMB},${al * 0.25})`; ctx.lineWidth = k.w * 3;
        ctx.beginPath(); ctx.arc(cx, cy, R * k.r, a, a + k.len); ctx.stroke();
        ctx.strokeStyle = `rgba(${k.ion ? ION : GOLD},${al})`; ctx.lineWidth = k.w;
        ctx.beginPath(); ctx.arc(cx, cy, R * k.r, a, a + k.len); ctx.stroke();
      });
      // Dotted ring
      for (let i = 0; i < (hero ? 150 : 96); i++) {
        const a = (i / 96) * TAU + s * 0.02;
        ctx.fillStyle = `rgba(${AMB},${(i % 8 === 0 ? 0.6 : 0.2) * RING})`;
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
      const ry = phase * 0.16 + tiltY, tilt = 0.38 + Math.sin(s * 0.13) * 0.08 + tiltX;
      const cy1 = Math.cos(ry), sy1 = Math.sin(ry), ct = Math.cos(tilt), st = Math.sin(tilt);
      const Rm = R * (hero ? 0.74 : 0.6);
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
        ctx.strokeStyle = `rgba(${CYAN},${0.06 + (0.3 + 0.25 * energy) * ((a.d + b.d) / 2) ** 2})`;
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
      });
      nodes.forEach((n) => {
        const fl = 0.55 + 0.45 * Math.sin(s * 2.1 + n.ph);
        ctx.fillStyle = `rgba(${GOLD},${(0.25 + 0.75 * n.p.d) * fl})`;
        ctx.beginPath(); ctx.arc(n.p.x, n.p.y, (0.6 + 1.8 * n.p.d) * (hero ? 1.25 : 1), 0, TAU); ctx.fill();
      });

      // Signals travelling along synapses
      if (!reduce && t - lastPulse > 110 * (1 - 0.8 * energy)) {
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

      // Lightning discharges
      if (!reduce && s > nextBolt) {
        makeBolt(s);
        if (Math.random() < 0.35 + 0.5 * energy) makeBolt(s);
        nextBolt = s + (1.2 + Math.random() * 3.2) * (1 - 0.75 * energy);
      }
      for (let k = bolts.length - 1; k >= 0; k--) {
        const b = bolts[k];
        const q = (s - b.t0) / b.life;
        if (q >= 1) { bolts.splice(k, 1); continue; }
        const flick = (1 - q) * (0.7 + 0.3 * Math.random());
        const col = b.red ? RED : AMB;
        ctx.lineJoin = "round";
        ctx.strokeStyle = `rgba(${col},${0.18 * flick})`; ctx.lineWidth = 7; strokePath(b.pts);
        ctx.strokeStyle = `rgba(${b.red ? RED : ION},${0.35 * flick})`; ctx.lineWidth = 3; strokePath(b.pts);
        ctx.strokeStyle = `rgba(240,250,255,${0.95 * flick})`; ctx.lineWidth = 1.1; strokePath(b.pts);
        if (b.fork) { ctx.strokeStyle = `rgba(${GOLD},${0.5 * flick})`; ctx.lineWidth = 0.8; strokePath(b.fork); }
        const flash = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 0.5);
        flash.addColorStop(0, `rgba(${AMB},${0.12 * flick})`); flash.addColorStop(1, `rgba(${AMB},0)`);
        ctx.fillStyle = flash; ctx.fillRect(0, 0, W, H);
      }

      // Hub
      const beat = 1 + (0.08 + 0.12 * energy) * Math.sin(s * (2.4 + 6 * energy));
      const hub = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 0.16 * beat);
      hub.addColorStop(0, "rgba(240,250,255,0.95)");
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

  /* ---- Forms ---- */
  const fmt = (v, d = 0) => (Number.isFinite(v) ? v.toFixed(d) : "—");

  function portion(form) {
    if (form.dataset.ready) return;
    form.dataset.ready = "1";
    const per = { kcal: +form.dataset.kcal, p: +form.dataset.p, c: +form.dataset.c, f: +form.dataset.f };
    const grams = form.querySelector("[data-grams]");
    const out = (k) => form.querySelector(`[data-out="${k}"]`);
    const update = () => {
      const g = parseFloat(grams.value);
      out("kcal").textContent = fmt((per.kcal * g) / 100);
      out("p").textContent = fmt((per.p * g) / 100, 1);
      out("c").textContent = fmt((per.c * g) / 100, 1);
      out("f").textContent = fmt((per.f * g) / 100, 1);
    };
    grams.addEventListener("input", update);
    form.querySelectorAll("[data-set-grams]").forEach((b) =>
      b.addEventListener("click", () => { grams.value = b.dataset.setGrams; update(); grams.focus(); }));
    update();
    if (form.closest("#portion")) {
      form.scrollIntoView({ behavior: "smooth", block: "nearest" });
      grams.focus({ preventScroll: true });
      grams.select();
    }
  }

  function macroCalc(form) {
    if (form.dataset.ready) return;
    form.dataset.ready = "1";
    const out = form.querySelector("[data-macro-sum]");
    const val = (n) => parseFloat(form.querySelector(`[name="${n}"]`).value) || 0;
    const update = () => {
      const sum = val("protein_g") * 4 + val("carbs_g") * 4 + val("fat_g") * 9;
      const diff = sum - val("kcal");
      out.textContent = `Macros add up to ${fmt(sum)} kcal (${diff >= 0 ? "+" : "−"}${fmt(Math.abs(diff))} vs target)`;
    };
    form.addEventListener("input", update);
    update();
  }

  // Confirm dangerous submits
  document.addEventListener("submit", (e) => {
    const msg = e.target.dataset && e.target.dataset.confirm;
    if (msg && !window.confirm(msg)) e.preventDefault();
  });

  // Collapse the picker once a food is chosen; reopen on typing or "other food".
  document.addEventListener("htmx:afterSwap", (e) => {
    if (e.detail.target.id === "portion") e.detail.target.closest(".logger")?.classList.add("has-pick");
  });
  document.addEventListener("input", (e) => {
    if (e.target.matches(".logger input[name=q]")) e.target.closest(".logger").classList.remove("has-pick");
  });
  document.addEventListener("click", (e) => {
    const again = e.target.closest("[data-picker-again]");
    if (!again) return;
    const logger = again.closest(".logger");
    logger.classList.remove("has-pick");
    logger.querySelector("#portion").innerHTML = "";
    logger.querySelector("input[name=q]").focus();
  });

  // Highlight the picked food
  document.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-food-pick]");
    if (!btn) return;
    document.querySelectorAll("[data-food-pick].is-picked").forEach((b) => b.classList.remove("is-picked"));
    btn.classList.add("is-picked");
  });

  // Picker results need the day/return context of the logger they belong to.
  document.addEventListener("htmx:configRequest", (e) => {
    const picker = document.getElementById("food-results");
    if (picker && e.detail.path.includes("/portion")) {
      e.detail.parameters.day = picker.dataset.day;
      e.detail.parameters.return_to = picker.dataset.return;
    }
  });

  // +/- steppers for weight and reps
  document.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-step]");
    if (!btn) return;
    const input = btn.closest("form").querySelector(`[name="${btn.dataset.for}"]`);
    const step = parseFloat(btn.dataset.step);
    const next = Math.max(parseFloat(input.min || "0"), (parseFloat(input.value) || 0) + step);
    input.value = Number.isInteger(step) ? String(Math.round(next)) : String(Math.round(next * 100) / 100);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });

  // Rest timers: time since the last set of each exercise.
  function restTimers() {
    document.querySelectorAll("[data-rest-since]").forEach((form) => {
      const out = form.querySelector("[data-rest]");
      if (!out) return;
      const secs = Math.max(0, Math.floor((Date.now() - Date.parse(form.dataset.restSince)) / 1000));
      out.textContent = secs < 3600 ? `· rest ${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}` : "";
    });
  }
  window.setInterval(restTimers, 1000);

  // Goal form: show the exercise picker only for metrics that need one.
  function goalForm(form) {
    if (form.dataset.ready) return;
    form.dataset.ready = "1";
    const src = form.querySelector("[data-source]");
    const ref = form.querySelector("[data-ref-field]");
    const manual = form.querySelector("[data-manual-field]");
    const unit = form.querySelector('[name="unit"]');
    const update = () => {
      const opt = src.selectedOptions[0];
      ref.hidden = opt.dataset.needsRef !== "1";
      manual.hidden = opt.value !== "manual";
      if (opt.dataset.unit && !unit.value) unit.value = opt.dataset.unit;
    };
    src.addEventListener("change", update);
    update();
  }

  // The core "thinks" while a command runs.
  document.addEventListener("htmx:beforeRequest", (e) => {
    if (e.detail.elt.matches && e.detail.elt.matches("[data-cmd-form]")) {
      document.dispatchEvent(new CustomEvent("kaizen:thinking", { detail: true }));
    }
  });
  document.addEventListener("htmx:afterRequest", (e) => {
    if (e.detail.elt.matches && e.detail.elt.matches("[data-cmd-form]")) {
      // keep the surge visible for a beat, then settle
      window.setTimeout(() => document.dispatchEvent(new CustomEvent("kaizen:thinking", { detail: false })), 900);
    }
  });
  document.addEventListener("click", (e) => {
    if (e.target.closest(".home__core")) document.querySelector("[data-cmd-form] [name=q]")?.focus();
  });

  // Command bar: clear on success, example chips fill + run, "/" focuses the bar.
  document.addEventListener("htmx:afterRequest", (e) => {
    const form = e.detail.elt;
    if (form.matches && form.matches("[data-cmd-form]") && e.detail.successful) {
      const input = form.querySelector("[name=q]");
      input.dataset.last = input.value;
      input.value = "";
    }
  });
  document.addEventListener("click", (e) => {
    const chip = e.target.closest("[data-cmd]");
    if (!chip) return;
    const form = document.querySelector("[data-cmd-form]");
    if (!form) return;
    form.querySelector("[name=q]").value = chip.dataset.cmd;
    form.querySelector("[name=q]").focus();
  });
  document.addEventListener("keydown", (e) => {
    const input = document.querySelector("[data-cmd-form] [name=q]");
    if (!input) return;
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName);
    if (e.key === "/" && !typing) { e.preventDefault(); input.focus(); }
    if (e.key === "ArrowUp" && document.activeElement === input && !input.value && input.dataset.last) {
      input.value = input.dataset.last;
    }
    if (e.key === "Escape" && document.activeElement === input) input.blur();
  });

  // Free Chart.js instances before HTMX replaces their canvas (long-running wall display).
  document.addEventListener("htmx:beforeSwap", (e) => {
    if (!window.Chart) return;
    e.detail.target.querySelectorAll("canvas").forEach((c) => {
      const chart = window.Chart.getChart(c);
      if (chart) chart.destroy();
    });
  });

  function init(root) {
    root.querySelectorAll("[data-goal-form]").forEach(goalForm);
    restTimers();
    massChart(root);
    root.querySelectorAll("[data-portion]").forEach(portion);
    root.querySelectorAll("[data-macro-calc]").forEach(macroCalc);
    root.querySelectorAll("[data-core]").forEach(core);
  }

  document.addEventListener("DOMContentLoaded", () => { init(document); clock(); });

  // Installable app: register the service worker (needs HTTPS or localhost).
  if ("serviceWorker" in navigator && window.isSecureContext) {
    window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
  }
  document.addEventListener("htmx:afterSettle", (e) => init(e.target));
})();
