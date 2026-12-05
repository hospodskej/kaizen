// svelte.config.js: settings for the Svelte compiler.
import { vitePreprocess } from "@sveltejs/vite-plugin-svelte";

export default {
  // Preprocessing lets .svelte files use TypeScript inside <script lang="ts">.
  preprocess: vitePreprocess(),
};
