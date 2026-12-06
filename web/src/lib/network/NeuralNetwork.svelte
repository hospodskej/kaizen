<!--
  NeuralNetwork.svelte: the floating network as a reusable component.

  This file only *wires things together*: it owns the <canvas>, runs the animation loop
  and listens to browser events. The actual work lives in plain TypeScript modules:
    network.ts   builds the graph and projects it to the screen
    camera.ts    which way it's turned: idle spin, or turning to face a node
    activity.ts  signals and cascades
    renderer.ts  draws a frame
  Usage: <NeuralNetwork /> or with options, e.g. <NeuralNetwork nodeCount={250} />.
  It fills whatever box its parent gives it, and redraws when that box changes size.
  Give it a `focus` to turn a node to the front (see segments.ts); `onfocused` is called
  when it gets there.
-->
<script lang="ts">
  import { onMount } from "svelte";
  import { Activity } from "./activity";
  import { Camera, DEFAULT_TURN_SECONDS, facing, type Focus } from "./camera";
  import { createNetwork, nodeToward, project, type View } from "./network";
  import { readPalette } from "./palette";
  import { drawFrame } from "./renderer";

  // Props are the component's inputs. The `?` makes each one optional.
  interface Props {
    nodeCount?: number;
    linksPerNode?: number;
    seed?: number;
    /** Seconds between spontaneous sparks. */
    sparkInterval?: number;
    cascadeChance?: number;
    /** Seconds for one full turn of the slow idle spin (bigger = slower). */
    turnSeconds?: number;
    /** Turn this node to the front, or null for the idle spin. */
    focus?: Focus | null;
    /** Called once the focused node has arrived at the front. */
    onfocused?: () => void;
  }

  // $props() is a Svelte 5 "rune": it reads the props passed in by the parent. Values
  // after `=` are defaults used when the parent doesn't pass that prop.
  let {
    nodeCount = 170,
    linksPerNode = 4,
    seed = 20261205,
    sparkInterval = 0.25,
    cascadeChance = 0.42,
    turnSeconds = DEFAULT_TURN_SECONDS,
    focus = null,
    onfocused,
  }: Props = $props();

  // Filled in by `bind:this` in the markup below once the <canvas> exists.
  let canvas: HTMLCanvasElement;

  // Set once the animation starts (in onMount). `| undefined` because they don't exist
  // yet when the component is created.
  let activity: Activity | undefined;
  let applyFocus: ((f: Focus | null) => void) | undefined;
  let focusedScreen: (() => { x: number; y: number } | null) | undefined;

  /**
   * Fire a burst of signals from random nodes, e.g. as a reaction to a command. An
   * exported function can be called by the parent through `bind:this`.
   */
  export function burst(count = 8): void {
    // performance.now() runs on the same clock as the animation loop's timestamps.
    const now = performance.now() / 1000;
    for (let i = 0; i < count; i++) activity?.spark(now); // ?. = skip if undefined
  }

  /** Where the focused node is right now, in page (viewport) coordinates, or null. */
  export function focusPoint(): { x: number; y: number } | null {
    return focusedScreen?.() ?? null;
  }

  // $effect re-runs whenever a reactive value it reads changes: here, the `focus` prop.
  // So when the parent opens or closes a segment, the camera starts turning.
  // Read `focus` into a variable first: in `applyFocus?.(focus)`, if applyFocus didn't
  // exist yet, `?.` would skip the whole call, *including reading focus*, and Svelte
  // would never know this effect depends on it (it tracks only what actually gets read).
  $effect(() => {
    const target = focus;
    applyFocus?.(target);
  });

  // onMount runs once, after the component is on the page (the canvas exists by then).
  // The function it returns runs when the component is removed: that's where we clean up.
  onMount(() => {
    const context = canvas.getContext("2d");
    if (!context) return; // canvas unsupported: nothing to draw
    const ctx: CanvasRenderingContext2D = context;

    const network = createNetwork({ nodeCount, linksPerNode, seed });
    // `live` and `activity` are the same object. Inside onMount we use the local `live`,
    // which TypeScript knows is always set; `activity` is for burst(), called from outside.
    const live = new Activity(network, {
      signalSeconds: 0.85,
      cascadeChance,
      maxSignals: 90,
      chargeDecay: 1.6,
      random: Math.random, // live randomness on screen; tests use a seeded one
    });
    activity = live;
    const camera = new Camera(turnSeconds);

    // Some people turn on "reduce motion" in their OS settings: we then show still frames,
    // and turning to a node happens instantly.
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const view: View = { width: 0, height: 0, radius: 0 };
    // The colours, read once from the theme's CSS variables (src/theme.css).
    const palette = readPalette(getComputedStyle(document.documentElement));

    let focusNode: number | null = null; // index of the node being focused, if any
    let focusLabel = "";
    let highlight = 0; // how visible the focused node's mark is, 0..1
    let wasFocused = false;
    let last = 0; // time of the last frame, in seconds

    function render(t: number): void {
      project(network, camera, t, view); // the camera holds the current spin and tilt
      const mark = focusNode === null ? null : { node: focusNode, label: focusLabel, amount: highlight };
      drawFrame(ctx, network, live, palette, view, t, mark);
    }

    applyFocus = (f) => {
      const now = last || performance.now() / 1000; // "now" on the animation's clock
      if (f) {
        const index = nodeToward(network, f.direction);
        if (index === focusNode && camera.focused) return; // already there
        focusNode = index;
        focusLabel = f.label;
        const node = network.nodes[index];
        if (node) camera.focus(facing(node), now, reduceMotion ? 0 : undefined);
      } else {
        camera.focus(null, now, reduceMotion ? 0 : undefined);
      }
      wasFocused = false;
      if (reduceMotion) {
        highlight = f ? 1 : 0;
        render(4);
        if (f) onfocused?.();
      }
    };

    focusedScreen = () => {
      const node = focusNode === null ? undefined : network.nodes[focusNode];
      if (!node || !camera.focused) return null;
      const box = canvas.getBoundingClientRect();
      return { x: box.left + node.screen.x, y: box.top + node.screen.y };
    };

    // Match the canvas's pixels to its size on the page (CSS makes it fill its parent). On
    // high-density ("retina") screens one CSS pixel is several real pixels
    // (devicePixelRatio): we draw at that resolution so it stays sharp.
    function resize(): void {
      const dpr = Math.min(window.devicePixelRatio || 1, 2); // cap at 2x to save battery
      view.width = canvas.clientWidth;
      view.height = canvas.clientHeight;
      view.radius = Math.min(view.width, view.height) * 0.38;
      canvas.width = Math.round(view.width * dpr);
      canvas.height = Math.round(view.height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); // draw in CSS pixels from here on
      if (reduceMotion) render(4);
    }

    let frameId = 0;
    let running = false;
    let lastSpark = 0;

    // The animation loop. requestAnimationFrame asks the browser to call `loop` before
    // the next screen refresh (usually 60 times per second), passing the time in ms.
    function loop(ms: number): void {
      if (!running) return;
      const t = ms / 1000;
      const dt = Math.min(0.05, t - last || 0); // seconds since the last frame (capped)
      last = t;
      if (t - lastSpark > sparkInterval) {
        lastSpark = t;
        live.spark(t);
      }
      live.step(t, dt);
      camera.update(t, dt);

      // Fade the focused node's mark in once it has arrived, and out when leaving.
      const goal = camera.focused ? 1 : 0;
      highlight += (goal - highlight) * Math.min(1, dt * 5);
      if (camera.focused && !wasFocused) {
        wasFocused = true;
        onfocused?.(); // tell the parent: the node is in place
      }
      if (!camera.focused && !camera.turning && highlight < 0.01) focusNode = null;

      render(t);
      frameId = requestAnimationFrame(loop);
    }

    function setRunning(on: boolean): void {
      if (on && !running) {
        running = true;
        frameId = requestAnimationFrame(loop);
      } else if (!on) {
        running = false;
        cancelAnimationFrame(frameId);
      }
    }

    // Pause when the tab is hidden: no point drawing what nobody sees.
    function onVisibilityChange(): void {
      setRunning(!document.hidden && !reduceMotion);
    }

    // A ResizeObserver calls `resize` whenever the canvas's box changes size: when the
    // window resizes, but also when the layout around it changes (e.g. a phone keyboard).
    const observer = new ResizeObserver(resize);
    observer.observe(canvas);
    document.addEventListener("visibilitychange", onVisibilityChange);

    resize();
    applyFocus(focus);
    if (reduceMotion) render(4);
    else setRunning(true);

    // Cleanup: stop the loop and remove listeners, or they'd keep running after the
    // component disappears (a memory leak).
    return () => {
      setRunning(false);
      observer.disconnect();
      activity = undefined;
      applyFocus = undefined;
      focusedScreen = undefined;
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  });
</script>

<!-- aria-hidden: purely decorative, so screen readers skip it. -->
<canvas bind:this={canvas} aria-hidden="true"></canvas>

<style>
  /* Styles in a component are *scoped*: this rule only affects this component's canvas. */
  canvas {
    display: block; /* removes the small gap below inline elements */
    width: 100%;
    height: 100%;
  }
</style>
