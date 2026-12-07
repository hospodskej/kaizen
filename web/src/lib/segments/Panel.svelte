<!--
  Panel.svelte: the frame every segment screen shares. A title bar, optional controls on
  the right of it, and the content; it pops out of the segment's node (see pop.ts).

  Usage:
    <Panel title="Tasks" origin={origin} delay={80}>
      ...content...
      {#snippet controls()} ...buttons... {/snippet}
    </Panel>
-->
<script lang="ts">
  import type { Snippet } from "svelte";
  import { popFrom } from "./pop";

  interface Props {
    title: string;
    /** Where the segment's node is: the panel pops out of (and back into) it. */
    origin: { x: number; y: number } | null;
    /** Milliseconds to wait before popping out, so panels appear one after another. */
    delay?: number;
    /** Where it sits in its segment's grid layout (a CSS grid-area name). */
    area: string;
    /** A *snippet* is a reusable piece of markup passed in by the parent. `children` is
     *  whatever is written between <Panel> and </Panel>. */
    children: Snippet;
    controls?: Snippet;
  }
  let { title, origin, delay = 0, area, children, controls }: Props = $props();
</script>

<!-- in: plays when the panel appears, out: when it goes. aria-label names the region for
     screen readers. -->
<section
  class="panel"
  data-area={area}
  aria-label={title}
  in:popFrom={{ origin, delay }}
  out:popFrom={{ origin, duration: 320 }}
>
  <header>
    <h2>{title}</h2>
    {#if controls}<div class="controls">{@render controls()}</div>{/if}
  </header>
  <div class="body">{@render children()}</div>
</section>

<style>
  .panel {
    pointer-events: auto; /* the segment's overlay lets clicks through; panels catch them */
    position: relative;
    display: flex;
    flex-direction: column;
    min-height: 0; /* lets the body scroll instead of the panel growing past the screen */
    padding: 14px 16px 16px;
    background: rgba(var(--kaizen-panel), 0.86);
    border: 1px solid rgba(var(--kaizen-edge), 0.22);
    color: rgba(var(--kaizen-node), 0.9);
    font-family: ui-monospace, "SF Mono", "Cascadia Mono", Menlo, Consolas, "DejaVu Sans Mono", monospace;
    font-size: 14px;
    line-height: 1.45;
  }

  /* Corner brackets, drawn with two pseudo-elements: ::before and ::after are extra boxes
     CSS adds inside an element without any HTML. Each draws two corners with borders. */
  .panel::before,
  .panel::after {
    content: "";
    position: absolute;
    width: 12px;
    height: 12px;
    border-color: rgba(var(--kaizen-glow), 0.9);
    border-style: solid;
    pointer-events: none;
  }
  .panel::before {
    top: -1px;
    left: -1px;
    border-width: 2px 0 0 2px;
  }
  .panel::after {
    bottom: -1px;
    right: -1px;
    border-width: 0 2px 2px 0;
  }

  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 10px;
  }

  h2 {
    margin: 0;
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: rgb(var(--kaizen-glow));
  }

  .controls {
    display: flex;
    gap: 4px;
  }

  .body {
    min-height: 0;
    overflow-y: auto; /* long lists scroll inside the panel */
  }
</style>
