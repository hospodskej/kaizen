# Kaizen 改善

A floating neural network. Nothing else.

![The network](screenshot.jpg)

## Run it

Open `index.html` in a browser. No build step, no dependencies, no server.

To serve it instead (e.g. for another device on your network):

```bash
python3 -m http.server 8000
```

Then open http://127.0.0.1:8000.

## What it does

About 170 nodes inside a sphere, each linked to its nearest neighbours. The network
slowly turns, bobs and breathes. Signals travel along the links, and when one arrives
the node flares and sometimes fires onward, so activity ripples through the mesh. On a
desktop it tilts toward your cursor. With reduced motion enabled it shows a still frame.

All of it is in `neural.js` (one canvas, plain JavaScript).
