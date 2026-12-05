<!--
  App.svelte: the root component, i.e. the whole page.

  A Svelte component is one file with up to three parts:
    <script>  logic (TypeScript here, thanks to lang="ts")
    markup    HTML-like template, below the script
    <style>   CSS that only affects this component
  As the app grows, this is where pages and layout will be composed.
-->
<script lang="ts">
  import NeuralNetwork from "./lib/network/NeuralNetwork.svelte";
</script>

<NeuralNetwork />
