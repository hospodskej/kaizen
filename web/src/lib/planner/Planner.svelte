<!--
  Planner.svelte: the planner segment's screens: tasks on the left, the calendar at the
  top right, the selected day's agenda below it. They pop out of the planner's node one
  after another, and the network stays visible in the middle.

  Usage: <Planner origin={…} bind:this={planner} />, then planner.refresh() reloads (e.g.
  after `todo …` on the command line changed the data).
-->
<script lang="ts">
  import { onMount } from "svelte";
  import AgendaPanel from "./AgendaPanel.svelte";
  import CalendarPanel from "./CalendarPanel.svelte";
  import "./planner.css"; // shared control styles (global)
  import { PlannerState } from "./state.svelte";
  import TasksPanel from "./TasksPanel.svelte";

  interface Props {
    /** Where the planner's node is on the page: the panels pop out of it. */
    origin: { x: number; y: number } | null;
  }
  let { origin }: Props = $props();

  // One shared state for all three panels (see state.svelte.ts).
  const planner = new PlannerState();

  /** Reload everything from the backend. */
  export function refresh(): Promise<void> {
    return planner.load();
  }

  onMount(() => {
    let timer = 0;
    // `void`: start loading, deliberately not waiting for it here. Right after connecting
    // Google Calendar its first sync is still running: look again a few seconds later.
    void planner.load().then(() => {
      if (planner.google?.connected && !planner.google.lastSync) timer = window.setTimeout(refresh, 4000);
    });
    return () => window.clearTimeout(timer);
  });
</script>

<div class="planner">
  <!-- delay: each panel pops out a moment after the previous one. -->
  <TasksPanel {planner} {origin} delay={0} />
  <CalendarPanel {planner} {origin} delay={90} />
  <AgendaPanel {planner} {origin} delay={180} />
</div>

<style>
  /* A full-screen layer over the network that lets clicks through to what's under it
     (pointer-events: none); only the panels themselves catch clicks. */
  .planner {
    position: fixed;
    inset: 0;
    z-index: 1;
    pointer-events: none;
    display: grid;
    gap: 20px;
    padding: 32px;
    /* Three columns: tasks, empty middle (the network shows through), calendar/agenda.
       minmax(a, b) = at least a, at most b wide; 1fr takes the rest. */
    grid-template-columns: minmax(280px, 360px) 1fr minmax(300px, 380px);
    grid-template-rows: auto minmax(0, 1fr);
    /* Named areas: each quoted string is a row of the grid, "." an empty cell. */
    grid-template-areas:
      "tasks . calendar"
      "tasks . agenda";
  }

  /* Place each panel (they mark themselves with data-area; see Panel.svelte). :global(...)
     lets this component's styles reach into the child components' elements. */
  .planner :global([data-area="tasks"]) {
    grid-area: tasks;
    align-self: start; /* only as tall as its list, scrolling inside when it's long */
    max-height: 100%;
  }
  .planner :global([data-area="calendar"]) {
    grid-area: calendar;
  }
  .planner :global([data-area="agenda"]) {
    grid-area: agenda;
    align-self: start; /* only as tall as its content */
    max-height: 100%;
  }

  /* Mid-size screens: the command line, centred at the bottom, would reach under the
     panels, so stop them above it. */
  @media (max-width: 1279px) {
    .planner {
      bottom: 190px;
      padding-bottom: 12px;
    }
  }

  /* Phones and narrow windows: one scrolling column above the command line, the day's
     agenda first (the most useful at a glance), then tasks, then the calendar. */
  @media (max-width: 899px) {
    .planner {
      pointer-events: auto; /* the column itself scrolls */
      overflow-y: auto;
      padding: 16px;
      gap: 14px;
      grid-template-columns: minmax(0, 1fr);
      grid-template-rows: none;
      grid-template-areas: "agenda" "tasks" "calendar";
      align-content: start;
    }
    .planner :global(.panel) {
      background: rgba(var(--kaizen-panel), 0.94); /* more solid: it covers the network */
    }
    .planner :global([data-area="agenda"]),
    .planner :global([data-area="tasks"]) {
      max-height: none;
    }
  }
</style>
