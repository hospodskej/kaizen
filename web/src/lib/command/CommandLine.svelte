<!--
  CommandLine.svelte: a terminal-style prompt with its recent output above it.

  This file only wires things together: it keeps what's on screen and handles keys. Which
  commands run where lives in commands.ts (most run on the backend); the Up/Down history
  in history.ts.
  Usage: <CommandLine onsubmit={(command) => ...} onnavigate={(target) => ...} />
-->
<script lang="ts">
  import { onMount, tick } from "svelte";
  import { fade } from "svelte/transition";
  import { sendCommand } from "../api/client";
  import type { SegmentId } from "../segments/segments";
  import { runCommand } from "./commands";
  import { unexpired } from "./expiry";
  import { CommandHistory } from "./history";

  interface Props {
    /** Called with each command as it's submitted (before it has finished running). */
    onsubmit?: (command: string) => void;
    /** Called when a command opens a segment, or with "home" to close it. Escape on an
     *  empty command line also asks to go home. */
    onnavigate?: (target: SegmentId | "home") => void;
    /** Called after each command has finished (it may have changed data on screen). */
    oncomplete?: () => void;
    /** Keep the output to 5 lines (when panels are open, so it never covers them).
     *  Otherwise up to 10 lines show, the extra ones rising into the space above. */
    compact?: boolean;
  }
  let { onsubmit, onnavigate, oncomplete, compact = false }: Props = $props();

  interface Line {
    id: number; // a stable key, so Svelte knows which line is which when the list changes
    kind: "input" | "output" | "error";
    text: string;
    shownAt: number; // when it appeared (Date.now(), in ms): lines expire after 30 s
  }

  const MAX_LINES = 50; // older lines are forgotten

  // $state(...) is the Svelte 5 rune for reactive values: when they change, the parts of
  // the page that use them update automatically.
  let lines: Line[] = $state([]);
  let value = $state("");
  let input: HTMLInputElement;
  let nextId = 0;
  const history = new CommandHistory();

  function show(kind: Line["kind"], texts: string[]): void {
    const shownAt = Date.now();
    const added = texts.map((text) => ({ id: nextId++, kind, text, shownAt }));
    // [...a, ...b] (*spread*) builds a new array from both; slice(-n) keeps the last n.
    lines = [...lines, ...added].slice(-MAX_LINES);
  }

  /**
   * Show a message without a command being typed, e.g. the result of connecting Google
   * Calendar. Exported, so the page can call it through bind:this.
   */
  export function announce(kind: "output" | "error", text: string): void {
    show(kind, [text]);
  }

  // Commands run one after another, in the order typed, even if one has to wait for the
  // backend. `queue` is a Promise for "everything submitted so far has finished"; each new
  // command is chained onto it with .then().
  let queue: Promise<void> = Promise.resolve();

  function submit(event: SubmitEvent): void {
    event.preventDefault(); // stop the browser's default: reloading the page
    const command = value.trim();
    if (command === "") return;
    value = "";
    history.add(command);
    onsubmit?.(command); // ?.() calls it only if the parent passed one
    queue = queue.then(() => execute(command));
  }

  async function execute(command: string): Promise<void> {
    show("input", [command]);
    // try/catch: if anything inside `try` throws, `catch` handles it, so one broken command
    // can't stop the ones queued after it.
    try {
      const reply = await runCommand(command, { sendCommand: (input) => sendCommand(input) });
      if (reply.clear) lines = [];
      show(reply.kind, reply.lines);
      if (reply.navigate) onnavigate?.(reply.navigate);
    } catch {
      show("error", ["something went wrong running that command"]);
    }
    oncomplete?.();
  }

  // Up/Down browse the history. Escape clears the line, or on an empty line goes home.
  async function onKeydown(event: KeyboardEvent): Promise<void> {
    if (event.key === "ArrowUp") value = history.previous(value);
    else if (event.key === "ArrowDown") value = history.next();
    else if (event.key === "Escape" && value === "") onnavigate?.("home");
    else if (event.key === "Escape") value = "";
    else return;
    event.preventDefault(); // otherwise Up/Down also move the caret
    await tick(); // wait for Svelte to put the new text into the input...
    input.setSelectionRange(value.length, value.length); // ...then put the caret at the end
  }

  // Typing anywhere on the page goes to the command line, like a terminal.
  // But not while you're using something else that takes keys (a planner text field, or
  // Space on a check box or button): that key press belongs to it.
  function onWindowKeydown(event: KeyboardEvent): void {
    const typing = event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey;
    // closest() looks at the element and its ancestors for a match of the CSS selector.
    const target = event.target instanceof Element ? event.target : null;
    if (target?.closest("input, textarea, select, button, a, [contenteditable]")) return;
    // Focusing during keydown makes the browser deliver this key press to the input.
    if (typing) input.focus();
  }

  // How long a disappearing line takes to fade out. Zero for people who asked their system
  // to reduce motion: the line then simply goes.
  let fadeMs = $state(600);

  onMount(() => {
    // Focus right away on computers, but not on touch screens, where focusing would pop
    // up the on-screen keyboard over the page.
    if (window.matchMedia("(pointer: fine)").matches) input.focus();
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) fadeMs = 0;

    // Once a second, drop lines older than 30 s. unexpired() returns the same array when
    // nothing expired, so most ticks change nothing and redraw nothing.
    // setInterval runs a function repeatedly, every 1000 ms here.
    const timer = window.setInterval(() => {
      const kept = unexpired(lines, Date.now());
      if (kept !== lines) lines = kept;
    }, 1000);
    return () => window.clearInterval(timer); // stop it when the component goes away
  });
</script>

<!-- <svelte:window> attaches event listeners to the browser window, removed automatically
     when the component goes away. -->
<svelte:window onkeydown={onWindowKeydown} />

<section class="command">
  <!-- role="log" + aria-live: screen readers announce new lines as they appear. -->
  <div class="log" class:compact role="log" aria-live="polite">
    <!-- {#each list as item (key)} repeats the markup per item; the key tracks identity.
         slice(-n) keeps the newest n lines: older ones fade away. -->
    {#each lines.slice(compact ? -5 : -10) as line (line.id)}
      <!-- out:fade plays a fade-out *transition* when a line is removed, instead of it
           vanishing abruptly. ("in:" would animate it appearing; we don't.) -->
      <p class={line.kind} out:fade={{ duration: fadeMs }}>
        {line.kind === "input" ? `› ${line.text}` : line.text}
      </p>
    {/each}
  </div>

  <form onsubmit={submit}>
    <span class="prompt" aria-hidden="true">›</span>
    <!-- A label for screen readers; it's hidden visually (see .sr-only). -->
    <label for="command-input" class="sr-only">Command</label>
    <!-- bind:value keeps `value` and the input's text in sync, both ways. The other
         attributes stop phones from capitalising, correcting or suggesting commands. -->
    <input
      id="command-input"
      bind:this={input}
      bind:value
      onkeydown={onKeydown}
      placeholder="type help"
      autocomplete="off"
      autocapitalize="off"
      spellcheck="false"
      enterkeyhint="send"
    />
  </form>
</section>

<style>
  .command {
    /* Above the planner's layer (z-index 1), so the command line stays usable when
       panels are open. z-index only works on positioned elements, hence relative. */
    position: relative;
    z-index: 2;
    /* min(): as wide as 560px, but never wider than the screen minus 16px each side. */
    width: min(560px, calc(100% - 32px));
    margin: 0 auto;
    /* env(safe-area-inset-bottom) keeps clear of a phone's home bar. */
    padding-bottom: max(32px, env(safe-area-inset-bottom));
    font-family:
      ui-monospace, "SF Mono", "Cascadia Mono", Menlo, Consolas, "DejaVu Sans Mono", monospace;
    font-size: 16px; /* 16px or more stops phones from zooming in on focus */
    line-height: 1.5;
    color: rgba(var(--kaizen-node), 0.85);
  }

  /* A fixed height (5 lines), newest at the bottom: the area above (the network) never
     changes size as output comes and goes. Older lines fade out at the top. */
  /* A fixed height (5 lines) in the layout, newest at the bottom, so the network above
     never changes size as output comes and goes. Longer output (up to 10 lines, e.g.
     `help`) rises above that box into the empty space under the network: with
     justify-content: flex-end, content taller than the box overflows at the top. */
  /* (Named .log, not .output: each line carries its kind as a class, "output" among
     them, and a shared name would give every line the box's styles.) */
  .log {
    height: 7.5em;
    display: flex;
    flex-direction: column;
    justify-content: flex-end;
    overflow: visible;
    font-size: 14px;
  }

  /* Older lines fade in two steps. :nth-last-child(n + 6) matches the 6th-from-last line
     and everything before it. */
  .log p:nth-last-child(n + 6) {
    opacity: 0.6;
  }
  .log p:nth-last-child(n + 9) {
    opacity: 0.35;
  }

  /* With panels open: strictly 5 lines, the oldest fading out at the top edge. */
  .log.compact {
    overflow: hidden;
    mask-image: linear-gradient(to bottom, transparent, black 2.5em);
  }

  p {
    flex-shrink: 0; /* keep each line's full height; extra lines overflow at the top */
    margin: 0;
    white-space: pre-wrap; /* keep the spaces that line up `help`, but still wrap */
    overflow-wrap: anywhere;
  }

  .input {
    color: rgba(var(--kaizen-node), 0.45);
  }

  .error {
    color: rgba(var(--kaizen-error), 0.9);
  }

  form {
    display: flex;
    align-items: baseline;
    gap: 0.6em;
    margin-top: 0.4em;
    padding: 0.35em 0;
    border-bottom: 1px solid rgba(var(--kaizen-edge), 0.25);
    transition: border-color 0.2s;
  }

  /* :focus-within = while anything inside (the input) has focus. */
  form:focus-within {
    border-color: rgba(var(--kaizen-edge), 0.7);
  }

  .prompt {
    color: rgb(var(--kaizen-glow));
  }

  input {
    flex: 1;
    min-width: 0; /* lets the input shrink on narrow screens instead of overflowing */
    padding: 0;
    border: 0;
    outline: none; /* the underline above shows focus instead */
    background: transparent;
    color: inherit;
    font: inherit;
    caret-color: rgb(var(--kaizen-glow));
  }

  input::placeholder {
    color: rgba(var(--kaizen-node), 0.25);
  }

</style>
