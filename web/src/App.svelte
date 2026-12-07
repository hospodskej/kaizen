<!--
  App.svelte: the root component, i.e. the whole page.

  A Svelte component is one file with up to three parts:
    <script>  logic (TypeScript here, thanks to lang="ts")
    markup    HTML-like template, below the script
    <style>   CSS that only affects this component
  As the app grows, this is where pages and layout will be composed.
-->
<script lang="ts">
  import CommandLine from "./lib/command/CommandLine.svelte";
  import NeuralNetwork from "./lib/network/NeuralNetwork.svelte";
  import { SEGMENTS, type SegmentId } from "./lib/segments/segments";

  // bind:this below stores the components here, so we can call their exported functions.
  // ReturnType<typeof NeuralNetwork> is "whatever the component gives back": its exports.
  let network: ReturnType<typeof NeuralNetwork> | undefined = $state();

  // Which segment is open (null = home: just the network).
  let segment: SegmentId | null = $state(null);

  function navigate(target: SegmentId | "home"): void {
    const next = target === "home" ? null : target;
    if (next === segment) return; // already there
    segment = next;
  }

  // Adding the first segment's panels (see segments.ts and lib/segments/Panel.svelte):
  //  1. keep `let arrived = $state(false)` and `let origin = $state(null)`; set arrived to
  //     false in navigate(), so panels close while the network turns;
  //  2. pass onfocused={() => { origin = network?.focusPoint() ?? null; arrived = true; }}
  //     to <NeuralNetwork>: it's called once the segment's node faces you;
  //  3. render them after </main>: {#if segment === "notes" && arrived}<Notes {origin} />{/if}
  //     (they pop out of `origin`, the node's position on screen).
</script>

<main class="layout" class:open={segment !== null}>
  <div class="stage">
    <NeuralNetwork bind:this={network} focus={segment ? SEGMENTS[segment] : null} />
  </div>
  <!-- Every command sends a burst of signals through the network. -->
  <CommandLine onsubmit={() => network?.burst()} onnavigate={navigate} compact={segment !== null} />
</main>

<style>
  /* A column: the network above, the command line right below it, the pair centred. */
  .layout {
    height: 100%;
    display: flex;
    flex-direction: column;
    justify-content: center; /* share any leftover height above and below the pair */
  }

  /* On phones, while a segment is open, its panels fill the screen above the command
     line: pin the command line to the bottom so they meet exactly. */
  @media (max-width: 899px) {
    .layout.open {
      justify-content: flex-end;
    }
  }

  .stage {
    flex: 1; /* grow into the free height... */
    min-height: 0; /* ...and allow shrinking below its content's size (flexbox quirk) */
    /* ...but no taller than this, so the command line stays close under the network.
       vw/vh = 1% of the viewport's width/height. */
    max-height: min(100vw, 72vh);
  }
</style>
