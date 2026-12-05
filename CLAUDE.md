# Kaizen: project conventions

A single page showing a floating neural network. No backend, no data, no UI.

- Stack: Svelte 5 (runes) + TypeScript (strict) + Vite. The build is one self-contained
  `dist/index.html` (vite-plugin-singlefile) that must keep working when opened from disk.
- Keep logic in plain typed modules (`src/lib/network.ts`, `activity.ts`, `renderer.ts`);
  the Svelte component only wires the canvas, the loop and browser events.
- Keep the page empty apart from the canvas: no text, controls or panels.
- No runtime dependencies beyond Svelte; no CDNs.
- Respect `prefers-reduced-motion` (render a still frame) and pause when the tab is hidden.
- Before committing: `npm run check` (0 errors, 0 warnings), `npm test`, `npm run build`.
- Check visual changes with a Playwright screenshot on a phone (390 px) and a desktop
  (1440 px) viewport, of both `npm run dev` and the built file, and make sure the console
  shows no errors.
- No tool, assistant or generator attribution anywhere in the repo, commits or PRs.
