# Kaizen: project conventions

A single static page showing a floating neural network. No backend, no data, no UI.

- Files: `index.html` (page + minimal CSS), `neural.js` (the canvas animation), `README.md`.
- Keep it dependency-free: plain JavaScript, no build step, no CDNs, no frameworks.
- Keep the page empty apart from the canvas: no text, controls or panels.
- Respect `prefers-reduced-motion` (render a still frame) and pause when the tab is hidden.
- Check visual changes with a Playwright screenshot on a phone (390 px) and a desktop
  (1440 px) viewport, and make sure the console shows no errors.
- No tool, assistant or generator attribution anywhere in the repo, commits or PRs.
