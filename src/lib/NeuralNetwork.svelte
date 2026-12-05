<script lang="ts">
  import { onMount } from "svelte";
  import { Activity } from "./activity";
  import { createNetwork, project, type View } from "./network";
  import { drawFrame } from "./renderer";

  interface Props {
    nodeCount?: number;
    linksPerNode?: number;
    seed?: number;
    /** Seconds between spontaneous sparks. */
    sparkInterval?: number;
    cascadeChance?: number;
  }

  let {
    nodeCount = 170,
    linksPerNode = 4,
    seed = 20261205,
    sparkInterval = 0.25,
    cascadeChance = 0.42,
  }: Props = $props();

  let canvas: HTMLCanvasElement;

  onMount(() => {
    const context = canvas.getContext("2d");
    if (!context) return;
    const ctx: CanvasRenderingContext2D = context;

    const network = createNetwork({ nodeCount, linksPerNode, seed });
    const activity = new Activity(network, {
      signalSeconds: 0.85,
      cascadeChance,
      maxSignals: 90,
      chargeDecay: 1.6,
      random: Math.random,
    });
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const view: View = { width: 0, height: 0, radius: 0, tiltX: 0, tiltY: 0 };
    const target = { tiltX: 0, tiltY: 0 };

    function render(t: number): void {
      const frame = project(network, t, view);
      drawFrame(ctx, network, activity, frame, view, t);
    }

    function resize(): void {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      view.width = window.innerWidth;
      view.height = window.innerHeight;
      view.radius = Math.min(view.width, view.height) * 0.38;
      canvas.width = Math.round(view.width * dpr);
      canvas.height = Math.round(view.height * dpr);
      canvas.style.width = `${view.width}px`;
      canvas.style.height = `${view.height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (reduceMotion) render(4);
    }

    let frameId = 0;
    let running = false;
    let last = 0;
    let lastSpark = 0;

    function loop(ms: number): void {
      if (!running) return;
      const t = ms / 1000;
      const dt = Math.min(0.05, t - last || 0);
      last = t;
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

    function onPointerMove(e: PointerEvent): void {
      target.tiltY = (e.clientX / view.width - 0.5) * 0.6;
      target.tiltX = (e.clientY / view.height - 0.5) * 0.4;
    }

    function onVisibilityChange(): void {
      setRunning(!document.hidden && !reduceMotion);
    }

    const finePointer = window.matchMedia("(pointer: fine)").matches;
    window.addEventListener("resize", resize);
    if (finePointer) window.addEventListener("pointermove", onPointerMove, { passive: true });
    document.addEventListener("visibilitychange", onVisibilityChange);

    resize();
    if (reduceMotion) render(4);
    else setRunning(true);

    return () => {
      setRunning(false);
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", onPointerMove);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  });
</script>

<canvas bind:this={canvas} aria-hidden="true"></canvas>

<style>
  canvas {
    display: block;
  }
</style>
