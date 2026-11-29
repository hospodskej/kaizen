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

  function init(root) {
    massChart(root);
  }

  document.addEventListener("DOMContentLoaded", () => init(document));
  document.addEventListener("htmx:afterSettle", (e) => init(e.target));
})();
