import { svelte } from "@sveltejs/vite-plugin-svelte";
import { defineConfig } from "vitest/config";
import { viteSingleFile } from "vite-plugin-singlefile";

// Builds one self-contained dist/index.html (JS and CSS inlined), so the page still opens
// straight from disk with a double-click.
export default defineConfig({
  base: "./",
  plugins: [svelte(), viteSingleFile()],
  test: {
    include: ["src/**/*.test.ts"],
  },
});
