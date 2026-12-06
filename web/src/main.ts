// main.ts: the starting point of the web app. Vite loads this file first.

// `import` pulls code from other files or packages. mount() attaches a Svelte component
// to a DOM element on the page.
import { mount } from "svelte";
import App from "./App.svelte";
import "./theme.css"; // the colours (CSS variables), used by everything below
import "./app.css"; // global styles: importing a CSS file adds it to the page

// getElementById can return null if the element is missing, so TypeScript makes us check.
const target = document.getElementById("app");
if (!target) throw new Error("#app element missing in index.html");

export default mount(App, { target });
