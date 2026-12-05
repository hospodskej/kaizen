<!--
  NeuralNetwork.svelte: the floating network as a reusable component.

  This file only *wires things together*: it owns the <canvas>, runs the animation loop
  and listens to browser events. The actual work lives in plain TypeScript modules:
    network.ts   builds the graph and projects it to the screen
    activity.ts  signals and cascades
    renderer.ts  draws a frame
  Usage: <NeuralNetwork /> or with options, e.g. <NeuralNetwork nodeCount={250} />.
-->
<script lang="ts">
  import { onMount } from "svelte";
  import { Activity } from "./activity";
  import { createNetwork, project, type View } from "./network";
  import { drawFrame } from "./renderer";

  // Props are the component's inputs. The `?` makes each one optional.
  interface Props {
    nodeCount?: number;
    linksPerNode?: number;
    seed?: number;
    /** Seconds between spontaneous sparks. */
    sparkInterval?: number;
    cascadeChance?: number;
  }

  // $props() is a Svelte 5 "rune": it reads the props passed in by the parent. Values
  // after `=` are defaults used when the parent doesn't pass that prop.
  let {
    nodeCount = 170,
    linksPerNode = 4,
    seed = 20261205,
    sparkInterval = 0.25,
    cascadeChance = 0.42,
  }: Props = $props();

  // Filled in by `bind:this` in the markup below once the <canvas> exists.
  let canvas: HTMLCanvasElement;

  // onMount runs once, after the component is on the page (the canvas exists by then).
  // The function it returns runs when the component is removed: that's where we clean up.
  onMount(() => {
    const context = canvas.getContext("2d");
    if (!context) return; // canvas unsupported: nothing to draw
    const ctx: CanvasRenderingContext2D = context;

    const network = createNetwork({ nodeCount, linksPerNode, seed });
    const activity = new Activity(network, {
      signalSeconds: 0.85,
      cascadeChance,
      maxSignals: 90,
      chargeDecay: 1.6,
      random: Math.random, // live randomness on screen; tests use a seeded one
    });

    // Some people turn on "reduce motion" in their OS settings: we then show a still frame.
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const view: View = { width: 0, height: 0, radius: 0, tiltX: 0, tiltY: 0 };
    const target = { tiltX: 0, tiltY: 0 }; // where the pointer wants the tilt to go

    function render(t: number): void {
      const frame = project(network, t, view);
      drawFrame(ctx, network, activity, frame, view, t);
    }

    // Size the canvas to the window. On high-density ("retina") screens one CSS pixel is
    // several real pixels (devicePixelRatio): we draw at that resolution so it stays sharp.
    function resize(): void {
      const dpr = Math.min(window.devicePixelRatio || 1, 2); // cap at 2x to save battery
      view.width = window.innerWidth;
      view.height = window.innerHeight;
      view.radius = Math.min(view.width, view.height) * 0.38;
      canvas.width = Math.round(view.width * dpr);
      canvas.height = Math.round(view.height * dpr);
      canvas.style.width = `${view.width}px`;
      canvas.style.height = `${view.height}px`;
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
      // Ease the tilt towards the pointer instead of jumping: move a fraction each frame.
      const ease = Math.min(1, dt * 2.5);
      view.tiltX += (target.tiltX - view.tiltX) * ease;
      view.tiltY += (target.tiltY - view.tiltY) * ease;
      if (t - lastSpark > sparkInterval) {
        lastSpark = t;
        activity.spark(t);
      }
      activity.step(t, dt);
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

    // Map the pointer position (0..width) to a small tilt angle around the centre.
    function onPointerMove(e: PointerEvent): void {
      target.tiltY = (e.clientX / view.width - 0.5) * 0.6;
      target.tiltX = (e.clientY / view.height - 0.5) * 0.4;
    }

    // Pause when the tab is hidden: no point drawing what nobody sees.
    function onVisibilityChange(): void {
      setRunning(!document.hidden && !reduceMotion);
    }

    // Only follow the pointer on devices with a precise one (mouse, trackpad), not touch.
    const finePointer = window.matchMedia("(pointer: fine)").matches;
    window.addEventListener("resize", resize);
    if (finePointer) window.addEventListener("pointermove", onPointerMove, { passive: true });
    document.addEventListener("visibilitychange", onVisibilityChange);

    resize();
    if (reduceMotion) render(4);
    else setRunning(true);

    // Cleanup: stop the loop and remove listeners, or they'd keep running after the
    // component disappears (a memory leak).
    return () => {
      setRunning(false);
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", onPointerMove);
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
  }
</style>
