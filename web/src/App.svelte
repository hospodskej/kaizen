<!--
  App.svelte: the root component, i.e. the whole page.

  A Svelte component is one file with up to three parts:
    <script>  logic (TypeScript here, thanks to lang="ts")
    markup    HTML-like template, below the script
    <style>   CSS that only affects this component
  As the app grows, this is where pages and layout will be composed.
-->
<script lang="ts">
  import { onMount } from "svelte";
  import CommandLine from "./lib/command/CommandLine.svelte";
  import NeuralNetwork from "./lib/network/NeuralNetwork.svelte";
  import { googleReturn } from "./lib/planner/google";
  import Planner from "./lib/planner/Planner.svelte";
  import { SEGMENTS, type SegmentId } from "./lib/segments/segments";

  // bind:this below stores the components here, so we can call their exported functions.
  // ReturnType<typeof NeuralNetwork> is "whatever the component gives back": its exports.
  let network: ReturnType<typeof NeuralNetwork> | undefined = $state();
  let planner: ReturnType<typeof Planner> | undefined = $state();
  let commandLine: ReturnType<typeof CommandLine> | undefined = $state();

  // Which segment is open (null = home: just the network), and whether its node has
  // arrived at the front, so its panels can pop out of it.
  let segment: SegmentId | null = $state(null);
  let arrived = $state(false);
  let origin: { x: number; y: number } | null = $state(null);

  function navigate(target: SegmentId | "home"): void {
    const next = target === "home" ? null : target;
    if (next === segment) return; // already there
    segment = next;
    arrived = false; // panels close now; they reopen once the network has turned
  }

  // Coming back from connecting Google Calendar, the address ends in ?google=…: say how
  // it went, remove it from the address (history.replaceState changes the URL without
  // reloading), and after a successful connect open the planner.
  onMount(() => {
    const result = googleReturn(window.location.search);
    if (!result) return;
    window.history.replaceState(null, "", window.location.pathname);
    commandLine?.announce(result.kind, result.text);
    if (result.openPlanner) navigate("plans");
  });

  // Called by the network when the segment's node is in place.
  function onFocused(): void {
    origin = network?.focusPoint() ?? null;
    arrived = true;
  }
</script>

<main class="layout" class:open={segment !== null}>
  <div class="stage">
    <NeuralNetwork bind:this={network} focus={segment ? SEGMENTS[segment] : null} onfocused={onFocused} />
  </div>
  <!-- Every command sends a burst of signals through the network; afterwards an open
       planner reloads, in case the command changed it (e.g. `todo …`). -->
  <CommandLine
    bind:this={commandLine}
    onsubmit={() => network?.burst()}
    onnavigate={navigate}
    oncomplete={() => planner?.refresh()}
    compact={segment !== null}
  />
</main>

{#if segment === "plans" && arrived}
  <Planner bind:this={planner} {origin} />
{/if}

<style>
  /* A column: the network above, the command line right below it, the pair centred. */
  .layout {
    height: 100%;
    display: flex;
    flex-direction: column;
    justify-content: center; /* share any leftover height above and below the pair */
  }

  /* On phones, while a segment is open, its panels fill the screen above the command
     line: pin the command line to the bottom so they meet exactly (see Planner.svelte). */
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
