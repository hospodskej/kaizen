// vite.config.ts: settings for Vite, the tool that runs the dev server and builds the app.
//
// `npm run dev`   serves the app with instant reload while you edit.
// `npm run build` writes optimised, multi-file output to dist/ (HTML + hashed JS/CSS),
//                 which the Go backend serves in production.

import { svelte } from "@sveltejs/vite-plugin-svelte";
// Importing defineConfig from vitest/config (not "vite") also types the `test` section.
import { defineConfig } from "vitest/config";

export default defineConfig({
  // Plugins teach Vite new file types. This one compiles .svelte components to JavaScript.
  plugins: [svelte()],

  server: {
    port: 5173,
    // In development the browser talks to Vite (port 5173), but API calls must reach the
    // Go backend (port 8080). The proxy forwards every /api/... request there, so the app
    // can always call relative URLs like "/api/v1/health", in dev and in production alike.
    proxy: {
      "/api": "http://127.0.0.1:8080",
    },
  },

  // Vitest (the test runner) shares this config. Tests are files ending in .test.ts.
  test: {
    include: ["src/**/*.test.ts"],
  },
});
