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

  // bind:this below stores the network component here, so we can call its burst().
  // ReturnType<typeof NeuralNetwork> is "whatever the component gives back": its exports.
  let network: ReturnType<typeof NeuralNetwork> | undefined = $state();
</script>

<main class="layout">
  <div class="stage">
    <NeuralNetwork bind:this={network} />
  </div>
  <!-- Every command sends a burst of signals through the network. -->
  <CommandLine onsubmit={() => network?.burst()} />
</main>

<style>
  /* A column: the network above, the command line right below it, the pair centred. */
  .layout {
    height: 100%;
    display: flex;
    flex-direction: column;
    justify-content: center; /* share any leftover height above and below the pair */
  }

  .stage {
    flex: 1; /* grow into the free height... */
    min-height: 0; /* ...and allow shrinking below its content's size (flexbox quirk) */
    /* ...but no taller than this, so the command line stays close under the network.
       vw/vh = 1% of the viewport's width/height. */
    max-height: min(100vw, 72vh);
  }
</style>
