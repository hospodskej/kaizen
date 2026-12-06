<!--
  NeuralNetwork.svelte: the floating network as a reusable component.

  This file only *wires things together*: it owns the <canvas>, runs the animation loop
  and listens to browser events. The actual work lives in plain TypeScript modules:
    network.ts   builds the graph and projects it to the screen
    activity.ts  signals and cascades
    renderer.ts  draws a frame
  Usage: <NeuralNetwork /> or with options, e.g. <NeuralNetwork nodeCount={250} />.
  It fills whatever box its parent gives it, and redraws when that box changes size.
-->
<script lang="ts">
  import { onMount } from "svelte";
  import { Activity } from "./activity";
  import { DEFAULT_TURN_SECONDS, createNetwork, project, type View } from "./network";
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
    /** Seconds for one full turn of the slow spin (bigger = slower). */
    turnSeconds?: number;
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
  }: Props = $props();

  // Filled in by `bind:this` in the markup below once the <canvas> exists.
  let canvas: HTMLCanvasElement;

  // Set once the animation starts (in onMount). `| undefined` because it doesn't exist yet
  // when the component is created.
  let activity: Activity | undefined;

  /**
   * Fire a burst of signals from random nodes, e.g. as a reaction to a command. An
   * exported function can be called by the parent through `bind:this`.
   */
  export function burst(count = 8): void {
    // performance.now() runs on the same clock as the animation loop's timestamps.
    const now = performance.now() / 1000;
    for (let i = 0; i < count; i++) activity?.spark(now); // ?. = skip if undefined
  }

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

    // Some people turn on "reduce motion" in their OS settings: we then show a still frame.
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const view: View = { width: 0, height: 0, radius: 0 };
    // The colours, read once from the theme's CSS variables (src/theme.css).
    const palette = readPalette(getComputedStyle(document.documentElement));

    function render(t: number): void {
      project(network, t, view, turnSeconds); // fills in each node's screen position
      drawFrame(ctx, network, live, palette, view, t);
    }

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
    let last = 0;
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
    if (reduceMotion) render(4);
    else setRunning(true);

    // Cleanup: stop the loop and remove listeners, or they'd keep running after the
    // component disappears (a memory leak).
    return () => {
      setRunning(false);
      observer.disconnect();
      activity = undefined;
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
