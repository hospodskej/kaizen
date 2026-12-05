# Kaizen 改善

A floating neural network. Nothing else.

![The network](screenshot.jpg)

Built with Svelte 5 and TypeScript, bundled by Vite into a single self-contained
`dist/index.html`.

## Run it

Requires Node.js 20.19+ or 22.12+.

```bash
npm install
```

```bash
npm run dev
```

Then open http://localhost:5173. Changes reload instantly.

## Build

```bash
npm run build
```

This produces `dist/index.html` with all JavaScript and CSS inlined. Open it with a
double-click, or put it on any static host. No server is needed.

## Check

```bash
npm run check
```

```bash
npm test
```

`check` type-checks the TypeScript and Svelte code (fails on warnings). `test` runs the
unit tests for the network and the signals.

## How it works

| File | Role |
|---|---|
| `src/lib/network.ts` | Builds the graph (~170 nodes in a sphere, each linked to its nearest neighbours, seeded so the shape is the same every load) and projects it to the screen: slow spin, bob and breath, plus pointer tilt |
| `src/lib/activity.ts` | Signals travelling along links. On arrival a node flares and may fire onward, so activity ripples through the mesh |
| `src/lib/renderer.ts` | Draws one frame on a 2D canvas |
| `src/lib/NeuralNetwork.svelte` | The component: canvas, animation loop, resize, pointer tilt, pausing in hidden tabs, a still frame under reduced motion |
| `src/App.svelte` | The page: just the network |

The component takes optional props (`nodeCount`, `linksPerNode`, `seed`, `sparkInterval`,
`cascadeChance`) if you want a different network.
